"""작업 프로세스: python -m onmal.worker <job.json>
GUI 와 다른 프로세스에서 모델을 돌린다(모델이 죽어도 GUI 는 살고, 끝나면 GPU 메모리가 확실히 돌아온다).
stdout 에 한 줄짜리 JSON 으로 알린다: {"t":"stage"|"progress"|"log"|"result"|"error", ...}
job = {"mode":"asr"|"mt"|"all", "input": 미디어 경로, "segments": [..](mt 일 때), "src": "ko"|null(자동),
       "tgt": "en"|null, "asr": "qwen"|"whisper", "aligner": true, "device": "auto"|"cpu",
       "mt_model": gguf 경로, "mt_key": 모델 키, "only": [줄 번호](mt 일 때 고른 줄만 번역), "mt_opts": 번역 지시문·용어집(translate.DEFAULT_OPTS), "work": 작업 폴더}
일시정지: job["pause_file"] 이 있는 동안 다음 작업 단위 앞에서 기다린다. 정지: job["stop_file"] 을 만들면 멈춘다. 번역 중이면 지금까지 번역한 줄을 결과로 돌려주고, 인식 중이면 기존 결과를 건드리지 않는다."""
from __future__ import annotations

import json
import sys
import time
import traceback
from pathlib import Path


def emit(**kw) -> None:
    sys.stdout.write(json.dumps(kw, ensure_ascii=False) + "\n")
    sys.stdout.flush()


class Stopped(Exception):
    """사용자가 '정지'를 눌렀다(오류 아님)."""


def run(job: dict) -> dict:
    from . import model_info, models, paths
    stop_file = Path(job["stop_file"]) if job.get("stop_file") else None
    pause_file = Path(job["pause_file"]) if job.get("pause_file") else None

    def stopped() -> bool:
        """작업 단위(문장·묶음) 사이마다 불린다. 일시정지 파일이 있는 동안 여기서 기다린다(통신 중간에 멈추지 않아 안전)."""
        announced = False
        while pause_file and pause_file.exists() and not (stop_file and stop_file.exists()):
            if not announced:
                emit(t="paused")
                announced = True
            time.sleep(0.3)
        if announced:
            emit(t="resumed")
        return bool(stop_file and stop_file.exists())
    mode = job.get("mode", "all")
    result: dict = {"segments": job.get("segments") or [], "lang": job.get("src") or ""}
    work = Path(job.get("work") or paths.CACHE / "work")
    work.mkdir(parents=True, exist_ok=True)

    if mode == "selftest":
        return selftest(job["key"])
    if mode == "sync":
        return run_sync(job, work, stopped)

    if mode in ("asr", "all"):
        from . import asr, media
        emit(t="stage", stage="extract")
        media.probe(job["input"])
        wav = media.extract_wav(job["input"], work / "audio16k.wav")
        emit(t="stage", stage="asr")
        akey = job.get("asr_key") or next(k for k, m in models.CATALOG.items() if m.get("engine") == job.get("asr", "qwen"))
        eng = asr.make_engine(akey, device=job.get("device", "auto"), use_aligner=job.get("aligner", True))
        t0 = time.time()
        segs, lang = eng.transcribe(str(wav), job.get("src"), progress=lambda s, d, n: emit(t="progress", stage=s, done=d, total=n),
                                    cancelled=stopped)
        if stopped():
            raise Stopped
        emit(t="log", msg=f"{eng.name} ({eng.used_device}) {time.time() - t0:.1f}초, 구간 {len(segs)}개, 언어 {lang or '?'}")
        # 정렬기 끝 시각이 다음 줄 시작을 0.1초 안팎 넘는 경우가 있어(41분 시험 4건) 다음 줄 시작에 맞춘다
        for a, b in zip(segs, segs[1:]):
            if a["end"] > b["start"]:
                a["end"] = max(a["start"], b["start"])
        if job.get("snap", True):
            moved = asr.snap_to_speech(segs, asr.load_wav(str(wav)))
            emit(t="log", msg=f"자막 시작을 음성 파형에 맞춤: {moved}줄 조정")
        for sg in segs:                 # 원본 음성 기준 시각: 번역·글자 수정·싱크 보정으로는 바뀌지 않고 '원본 시각으로 되돌리기'에 씀
            sg["orig"] = [sg["start"], sg["end"]]
        if job.get("diarize"):
            from . import diarize
            if not diarize.available():
                emit(t="log", msg="화자 분리 모델이 없어 화자 구분을 건너뜁니다(모델 창에서 ‘화자 분리’ 받기)." if diarize.supported() else
                     "이 설치본에는 화자 분리에 필요한 실행 파일이 없어 화자 구분을 건너뜁니다.")
            else:
                emit(t="stage", stage="diar")
                t0 = time.time()
                n_spk, n_set = diarize.run(str(wav), segs, device=job.get("device", "auto"))
                emit(t="log", msg=f"화자 분리 {time.time() - t0:.1f}초: 화자 {n_spk}명, 화자가 확실한 줄 {n_set}/{len(segs)}개"
                     " (확실하지 않은 줄은 비워 두고 하이픈을 붙이지 않음)")
            if stopped():
                raise Stopped
        result = {"segments": segs, "lang": lang}
        emit(t="partial", **result)

    if mode in ("mt", "all") and job.get("tgt"):
        from .translate import SYSTEM_LLM, LlamaServer, sentence_groups, translate_segments
        only = set(job["only"]) if job.get("only") is not None else None    # 선택 구간 번역: 고른 줄 번호
        emit(t="stage", stage="mt_load")
        t0 = time.time()
        m = models.CATALOG.get(job.get("mt_key") or "", {})
        # 30B 는 그래픽 메모리(12GB)보다 커서 --fit on 으로 일부를 CPU 에 둔다
        layers = 0 if job.get("device") == "cpu" else (None if m.get("fit") else 99)
        if job.get("way"):      # 번역 방식이 1차 '자연스럽게' 지시를 정함(원문 충실 = 뺌)
            job["mt_opts"] = {**(job.get("mt_opts") or {}), "polish": job["way"] != "faithful"}
        think = bool(job.get("think")) and model_info.supports_think(job.get("mt_key") or "")
        lora_file = job.get("lora") or ""
        with LlamaServer(Path(job["mt_model"]), gpu_layers=layers, gen=m.get("gen"),
                         system=SYSTEM_LLM if m.get("engine") == "llm" else "", think=think, lora=lora_file) as srv:
            emit(t="log", msg=f"번역 모델 로딩 {time.time() - t0:.1f}초" + (" · 생각 모드 켬(느림)" if think else "")
                 + (f" · 맞춤 학습 결과 붙임: {Path(lora_file).parent.name}" if lora_file else ""))
            emit(t="stage", stage="mt")
            t0 = time.time()
            before = [s.get("tr_raw") for s in result["segments"]]
            translate_segments(srv, result["segments"], job["tgt"],
                               progress=lambda d, n: emit(t="progress", stage="mt", done=d, total=n),
                               cancelled=stopped, opts=job.get("mt_opts"), only=only)
        way0 = job.get("way") or "natural"
        meta = {"model": job.get("mt_key") or "", "way": way0, "think": think,      # 사용자 수정 데이터에 남길 번역 설정
                "lora": Path(lora_file).parent.name if lora_file else "",
                "refine": (job.get("refine_key") or "") if way0 == "natural_ctx" or (way0 == "natural" and job.get("refine")) else ""}
        for s, b in zip(result["segments"], before):
            if s.get("tr_raw") is not None and (s.get("tr_raw") != b or "mt" not in s):
                s["mt"] = meta
        if only is not None:   # 문장 일부만 골랐으면 같은 문장의 다른 줄도 함께 번역되므로, 2차 자연화도 그 줄까지
            only = {i for g in sentence_groups(result["segments"]) if only.intersection(g) for i in g}
            emit(t="log", msg=f"선택 구간 번역: {len(only)}줄(같은 문장의 이어진 줄 포함), 나머지 줄은 그대로")
        done = sum(1 for s in result["segments"] if s.get("tr"))
        flagged = sum(1 for s in result["segments"] if s.get("tr_flag"))
        emit(t="log", msg=f"번역 {time.time() - t0:.1f}초, 의심 표시 {flagged}개"
             + (f" · 정지: {done}/{len(result['segments'])}줄까지 번역함" if stopped() else ""))
        way = job.get("way") or "natural"
        rkey = job.get("refine_key") or ""
        if (way == "natural_ctx" or (way == "natural" and job.get("refine"))) and not stopped():
            if not rkey:
                emit(t="log", msg="2차 자연화 건너뜀: 설치된 범용 AI 모델(Gemma 4·Qwen4)이 없습니다. ‘모델’에서 Gemma 4 12B 를 받으세요.")
            else:
                from . import review
                rm = models.CATALOG[rkey]
                emit(t="stage", stage="nat_load")
                t0 = time.time()
                o = job.get("mt_opts") or {}
                user = "\n".join(x for x in ((("Style: " + o["style"].strip()) if (o.get("style") or "").strip() else ""),
                                             o.get("instructions", "")) if x.strip())
                with LlamaServer(models.path(rkey), gpu_layers=0 if job.get("device") == "cpu" else (None if rm.get("fit") else 99),
                                 ctx=8192, gen={**(rm.get("gen") or {}), **review.GEN}, system=review.SYSTEM, parallel=1) as srv:
                    emit(t="stage", stage="nat")
                    n, probs, _notes = review.naturalize(srv, result["segments"], job["tgt"], way == "natural_ctx", user,
                                                         progress=lambda d, k: emit(t="progress", stage="nat", done=d, total=k),
                                                         cancelled=stopped, keep_strength=o.get("intensity", "boost") == "boost",
                                                         only=only)
                emit(t="log", msg=f"2차 자연화({rm['short']}{', 문맥 교정' if way == 'natural_ctx' else ''}) {time.time() - t0:.1f}초, "
                                  f"다듬은 줄 {n}개" + (f", 건너뛴 묶음 {len(probs)}건" if probs else ""))
    return result


def selftest(key: str) -> dict:
    """모델을 실제로 불러와 짧은 시험 음성(안녕하세요. 음성 인식 시험입니다.)을 처리해 본다. 업데이트 뒤 검증·오프라인 시험용."""
    from . import asr, models, paths
    from .translate import SYSTEM_LLM, LlamaServer, build_prompt
    wav = str(paths.ROOT / "onmal" / "assets" / "selftest_ko.wav")
    t0 = time.time()
    m = models.CATALOG[key]
    kind = m["kind"]
    if kind == "diar":                      # 한 사람이 말하는 시험 음성 → 화자 1명이어야 함
        from . import diarize
        segs = [{"start": 0.0, "end": 1.0}, {"start": 1.8, "end": 3.5}]
        n_spk, n_set = diarize.run(wav, segs)
        out = f"화자 {n_spk}명 {[s['spk'] for s in segs]}" if n_spk == 1 else ""
        detail = out or f"화자 {n_spk}명(1명이어야 함)"
        ok = bool(out)
        emit(t="log", msg=f"자체 점검 {m['name']}: {'통과' if ok else '실패'} ({time.time() - t0:.0f}초) {detail}")
        if not ok:
            raise RuntimeError(f"{m['name']} 자체 점검 실패: {detail}")
        return {"segments": [], "lang": "", "selftest": {"key": key, "ok": ok, "out": out}}
    if kind == "mt":
        with LlamaServer(models.path(key), gpu_layers=None if m.get("fit") else 99, gen=m.get("gen"),
                         system=SYSTEM_LLM if m.get("engine") == "llm" else "") as srv:
            out = srv.chat(build_prompt("안녕하세요. 음성 인식 시험입니다.", "en", []))
        detail = out
    else:
        if kind == "punct":                     # 문장부호 모델: 부호 없는 일본어 한 줄에 부호가 붙고 글자는 그대로여야 함
            out = asr.punctuate(["今日はいい天気ですねどこに行きますか"])[0]
            ok = any(c in asr.PUNCT_JA for c in out)
            emit(t="log", msg=f"자체 점검 {m['name']}: {'통과' if ok else '실패'} ({time.time() - t0:.0f}초) {out}")
            if not ok:
                raise RuntimeError(f"{m['name']} 자체 점검 실패: 문장부호가 붙지 않았습니다.")
            return {"segments": [], "lang": "", "selftest": {"key": key, "ok": ok, "out": out}}
        if kind == "align" and key != "qwen-aligner":   # WhisperX 방식 정렬 모델: 엔진 점검(whisperx)에서 함께 확인
            key = "whisperx"
        eng = (asr.QwenEngine(use_aligner=True) if key == "qwen-aligner" else asr.make_engine(key, use_aligner=False)
               if models.CATALOG[key]["engine"] == "qwen" else asr.make_engine(key))
        if key in ("kotoba-whisper", "reazon-k2"):
            wav = str(paths.ROOT / "onmal" / "assets" / "selftest_ja.wav") if (paths.ROOT / "onmal" / "assets" / "selftest_ja.wav").exists() else wav
        segs, lang = eng.transcribe(wav, None)
        out = " ".join(s.get("text", "") for s in segs)
        detail = f"[{lang}] {out} / 구간 {len(segs)}개 {[(s['start'], s['end']) for s in segs]}"
    ok = bool(out.strip())
    emit(t="log", msg=f"자체 점검 {models.CATALOG[key]['name']}: {'통과' if ok else '실패'} ({time.time() - t0:.0f}초) {detail}")
    if not ok:
        raise RuntimeError(f"{models.CATALOG[key]['name']} 자체 점검 실패: 결과가 비어 있습니다.")
    return {"segments": [], "lang": "", "selftest": {"key": key, "ok": ok, "out": out}}


def run_sync(job: dict, work: Path, stopped) -> dict:
    """싱크 보정 제안: 원본 음성에 줄마다 원문을 정렬해 시각 제안 + 긴 번역 나누기 제안. 자막은 바꾸지 않고 제안만 돌려준다(적용은 화면에서)."""
    from . import asr, media, models, sync
    segs, rows, lang = job["segments"], job.get("rows") or list(range(len(job["segments"]))), job.get("src") or ""
    emit(t="stage", stage="extract")
    off = media.av_offset(job["input"])
    if off is not None and abs(off) >= 0.04:
        emit(t="log", msg=f"⚠ 영상과 음성의 시작 시각이 {off * 1000:+.0f}ms 다릅니다. 자막은 음성 기준으로 맞추므로 플레이어에 따라 "
                          "그만큼 어긋나 보일 수 있습니다(파일 자체의 문제).")
    elif off is not None:
        emit(t="log", msg=f"영상·음성 시작 차이 {off * 1000:+.0f}ms — 정상")
    wav = asr.load_wav(str(media.extract_wav(job["input"], work / "audio16k.wav")))
    key = sync.aligner_for(lang, job.get("aligner_key") or "")
    if not key:
        raise RuntimeError(f"이 언어({lang or '모름'})를 정렬할 모델이 없습니다. 원본 언어를 고르거나 ‘모델’에서 정렬 모델을 받으세요.")
    al = sync.ALIGNERS[key](device=job.get("device", "auto"))
    emit(t="stage", stage="sync")
    t0 = time.time()
    try:
        props = sync.propose(segs, rows, wav, lang, al, progress=lambda s, d, n: emit(t="progress", stage="sync", done=d, total=n),
                             cancelled=stopped)
    finally:
        al.close()
    if stopped():
        raise Stopped
    n_ch = sum(p["change"] for p in props)
    emit(t="log", msg=f"싱크 정렬({al.name}) {time.time() - t0:.1f}초: {len(props)}줄 중 바꿀 줄 {n_ch}, "
                      f"신뢰도 낮음 {sum(1 for p in props if p['new'] and p['conf'] < sync.LOW_CONF)}, 정렬 못 함 {sum(1 for p in props if not p['new'])}")
    splits = sync.split_proposals(segs, props) if job.get("split", True) else []
    if splits:
        mkey = job.get("split_model") or ""
        if mkey and models.installed(mkey):
            from .translate import LlamaServer
            m = models.CATALOG[mkey]
            emit(t="stage", stage="nat_load")
            with LlamaServer(models.path(mkey), gpu_layers=0 if job.get("device") == "cpu" else (None if m.get("fit") else 99),
                             gen=m.get("gen"), parallel=1) as srv:
                emit(t="stage", stage="split")
                for n, sp in enumerate(splits):
                    if stopped():
                        break
                    sp["tr_parts"] = sync.split_tr_llm(srv, *sp["src"], segs[sp["row"]].get("tr") or "")
                    sp["by"] = "AI" if sp["tr_parts"] else ""
                    emit(t="progress", stage="split", done=n + 1, total=len(splits))
        for sp in splits:
            if not sp["tr_parts"]:
                sp["tr_parts"], sp["by"] = sync.split_tr_fallback(segs[sp["row"]].get("tr") or "", sp["frac"]), "띄어쓰기"
        emit(t="log", msg=f"긴 번역 나누기 제안 {len(splits)}줄")
    return {"segments": segs, "lang": lang, "sync": {"props": props, "splits": splits, "aligner": key, "av_offset": off}}


# 라이브러리(torch·transformers·파일 시스템)가 낸 영어 오류 앞에 한국어 설명을 붙인다. 원문은 원인 추적용으로 괄호 뒤에 남긴다.
KO_ERRORS = [
    (("No module named",), "이 기능에 필요한 실행 파일이 이 설치본에 없습니다. Ver 1.2 전체 파일을 받아 업데이트한 경우 화자 분리·일본어 전용 인식·정밀 싱크 정렬은 쓸 수 없습니다. 다른 모델을 골라 주세요."),
    (("out of memory", "CUDA_ERROR_OUT_OF_MEMORY"), "GPU 메모리가 부족합니다. 다른 프로그램을 닫거나 처리 장치를 CPU 로 바꿔 다시 시도하세요."),
    (("No space left", "Errno 28"), "디스크 공간이 부족합니다. 공간을 확보한 뒤 다시 시도하세요."),
    (("Permission denied", "Errno 13", "Access is denied"), "파일에 접근할 권한이 없습니다. 다른 프로그램이 파일을 쓰고 있지 않은지 확인하세요."),
    (("No such file", "Errno 2", "cannot find the file"), "파일이나 폴더를 찾을 수 없습니다."),
    (("CUDA", "cuda", "cudnn", "cublas"), "GPU(CUDA) 처리 중 오류가 났습니다. 그래픽 드라이버를 확인하거나 처리 장치를 CPU 로 바꿔 보세요."),
    (("Connection", "timed out", "urlopen"), "번역 서버와 통신하지 못했습니다. 다시 시도하세요."),
    (("MemoryError",), "컴퓨터 메모리(RAM)가 부족합니다."),
]


def korean_error(e: BaseException) -> str:
    raw = f"{type(e).__name__}: {e}"
    if any("\uac00" <= c <= "\ud7a3" for c in str(e)):      # 이미 한국어로 쓴 오류(프로그램 자체 메시지)는 그대로
        return str(e)
    for keys, ko in KO_ERRORS:
        if any(k in raw for k in keys):
            return f"{ko}\n(원문 오류: {raw[:300]})"
    return f"처리 중 예상하지 못한 오류가 났습니다.\n(원문 오류: {raw[:300]})"


def main() -> int:
    job = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    try:
        emit(t="result", **run(job))
        return 0
    except Stopped:
        emit(t="stopped")
        return 0
    except Exception as e:  # noqa: BLE001
        emit(t="error", msg=korean_error(e), trace=traceback.format_exc()[-2000:])
        return 1


if __name__ == "__main__":
    sys.exit(main())
