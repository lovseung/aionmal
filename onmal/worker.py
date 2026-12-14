"""작업 프로세스: python -m onmal.worker <job.json>
GUI 와 다른 프로세스에서 모델을 돌린다(모델이 죽어도 GUI 는 살고, 끝나면 GPU 메모리가 확실히 돌아온다).
stdout 에 한 줄짜리 JSON 으로 알린다: {"t":"stage"|"progress"|"log"|"result"|"error", ...}
job = {"mode":"asr"|"mt"|"all", "input": 미디어 경로, "segments": [..](mt 일 때), "src": "ko"|null(자동),
       "tgt": "en"|null, "asr": "qwen"|"whisper", "aligner": true, "device": "auto"|"cpu",
       "mt_model": gguf 경로, "work": 작업 폴더}"""
from __future__ import annotations

import json
import sys
import time
import traceback
from pathlib import Path


def emit(**kw) -> None:
    sys.stdout.write(json.dumps(kw, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def run(job: dict) -> dict:
    from . import paths
    mode = job.get("mode", "all")
    result: dict = {"segments": job.get("segments") or [], "lang": job.get("src") or ""}
    work = Path(job.get("work") or paths.CACHE / "work")
    work.mkdir(parents=True, exist_ok=True)

    if mode in ("asr", "all"):
        from . import asr, media
        emit(t="stage", stage="extract")
        media.probe(job["input"])
        wav = media.extract_wav(job["input"], work / "audio16k.wav")
        emit(t="stage", stage="asr")
        eng = asr.ENGINES[job.get("asr", "qwen")](**({"use_aligner": job.get("aligner", True)} if job.get("asr", "qwen") == "qwen" else {}),
                                                   device=job.get("device", "auto"))
        t0 = time.time()
        segs, lang = eng.transcribe(str(wav), job.get("src"), progress=lambda s, d, n: emit(t="progress", stage=s, done=d, total=n))
        emit(t="log", msg=f"{eng.name} ({eng.used_device}) {time.time() - t0:.1f}초, 구간 {len(segs)}개, 언어 {lang or '?'}")
        # 정렬기 끝 시각이 다음 줄 시작을 0.1초 안팎 넘는 경우가 있어(41분 시험 4건) 다음 줄 시작에 맞춘다
        for a, b in zip(segs, segs[1:]):
            if a["end"] > b["start"]:
                a["end"] = max(a["start"], b["start"])
        result = {"segments": segs, "lang": lang}
        emit(t="partial", **result)

    if mode in ("mt", "all") and job.get("tgt"):
        from .translate import LlamaServer, translate_segments
        emit(t="stage", stage="mt_load")
        t0 = time.time()
        with LlamaServer(Path(job["mt_model"]), gpu_layers=0 if job.get("device") == "cpu" else 99) as srv:
            emit(t="log", msg=f"번역 모델 로딩 {time.time() - t0:.1f}초")
            emit(t="stage", stage="mt")
            t0 = time.time()
            translate_segments(srv, result["segments"], job["tgt"],
                               progress=lambda d, n: emit(t="progress", stage="mt", done=d, total=n))
        flagged = sum(1 for s in result["segments"] if s.get("tr_flag"))
        emit(t="log", msg=f"번역 {time.time() - t0:.1f}초, 의심 표시 {flagged}개")
    return result


def main() -> int:
    job = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    try:
        emit(t="result", **run(job))
        return 0
    except Exception as e:  # noqa: BLE001
        emit(t="error", msg=str(e), trace=traceback.format_exc()[-2000:])
        return 1


if __name__ == "__main__":
    sys.exit(main())
