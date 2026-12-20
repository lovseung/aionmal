"""음성 인식 모델 비교 2(2026-12-20, 수정 요청서 9번): runtime\\python.exe tools\\bench_asr2.py <모델 키> <결과 폴더>
실제 프로그램 경로(asr.make_engine → transcribe: 말소리 구간 → 인식 → 문장부호·정렬 → 자막 줄)를 그대로 쓴다.
엔진이 파일마다 모델을 다시 올리므로, 파일들을 무음 2초로 이어 붙여 한 번에 인식한다. 채점은 정답 전체를 이은 글과 결과 전체를
이은 글(시각 순서)로 한다 — Whisper 처럼 30초 단위 긴 구간을 내는 엔진은 한 구간이 두 파일에 걸쳐 파일별 채점이 틀어지기 때문.
파일별 결과(구간 가운데 시각으로 나눔)는 jsonl 에 참고용으로 남긴다.
- FLEURS 영어·일본어 각 40문장(정답 있음): WER(영어) / CER(일본어). 일본어 전용 모델은 일본어만.
- 검열 시험(cache/uncensored_wav 영어 12개): 남아야 할 낱말이 그대로 있는지, 별표 수.
- 말 시작 오차: 파일마다 단독으로 VAD(Silero, 여유 0)를 돌려 얻은 첫 말소리 시각을 기준으로, 그 파일에 들어간 첫 자막 줄의
  시작 시각과의 차이(중앙값·90%·0.2초/0.5초 이내 비율). 기준 자체가 VAD 라 수십 ms 오차가 있을 수 있다(상대 비교용).
- 처리 시간(모델 불러오기 포함), RTF(처리 시간/음성 길이), 그래픽 메모리 최대(nvidia-smi 표본, 화면 몫 포함)."""
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from metrics import cer_counts, wer_counts  # noqa: E402
from onmal import asr, models  # noqa: E402

KEY, OUT = sys.argv[1], Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)
JA_ONLY = models.CATALOG[KEY]["engine"] in ("kotoba", "reazon")
GAP = 2.0
peak = [0]


def vram() -> int:
    r = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True)
    return int(r.stdout.split()[0])


def watch():
    while True:
        peak[0] = max(peak[0], vram())
        time.sleep(0.5)


def joined(files: list[Path], name: str) -> tuple[Path, list[tuple[float, float]], float]:
    parts, spans, t = [], [], 0.0
    for f in files:
        a, sr = sf.read(str(f), dtype="float32")
        assert sr == 16000, f
        a = a if a.ndim == 1 else a.mean(1)
        parts += [a, np.zeros(int(GAP * sr), np.float32)]
        spans.append((t, t + len(a) / sr))
        t += len(a) / sr + GAP
    p = OUT / f"_{name}.wav"
    sf.write(str(p), np.concatenate(parts), 16000)
    return p, spans, t


def onset(f: Path) -> float:
    import torch
    from silero_vad import get_speech_timestamps, load_silero_vad
    a = sf.read(str(f), dtype="float32")[0]
    ts = get_speech_timestamps(torch.from_numpy(a if a.ndim == 1 else a.mean(1)), VAD, sampling_rate=16000, return_seconds=True,
                               speech_pad_ms=0)
    return float(ts[0]["start"]) if ts else 0.0


def run(files, name, lang_hint=None):
    wav, spans, dur = joined(files, name)
    eng = asr.make_engine(KEY)
    t0 = time.time()
    segs, lang = eng.transcribe(str(wav), lang_hint)
    el = time.time() - t0
    hyps = [[] for _ in files]
    firsts = [None] * len(files)
    for s in segs:
        mid = (s["start"] + s["end"]) / 2
        k = min(range(len(spans)), key=lambda i: 0 if spans[i][0] <= mid <= spans[i][1] else min(abs(mid - spans[i][0]), abs(mid - spans[i][1])))
        hyps[k].append(s.get("text") or "")
        if (s.get("text") or "").strip() and firsts[k] is None:
            firsts[k] = s["start"]
    wav.unlink()
    errs = [round(fs - (sp[0] + onset(f)), 3) for f, sp, fs in zip(files, spans, firsts) if fs is not None]
    return hyps, lang, el, dur, segs, getattr(eng, "used_device", ""), getattr(eng, "aligned", None), errs


def onset_stats(errs: list[float]) -> dict:
    a = sorted(abs(x) for x in errs)
    if not a:
        return {}
    return {"onset_med_ms": int(1000 * a[len(a) // 2]), "onset_p90_ms": int(1000 * a[int(len(a) * 0.9) - 1]),
            "onset_within_0.2s_pct": round(100 * sum(x <= 0.2 for x in a) / len(a), 1),
            "onset_within_0.5s_pct": round(100 * sum(x <= 0.5 for x in a) / len(a), 1),
            "onset_mean_signed_ms": int(1000 * sum(errs) / len(errs))}


from silero_vad import load_silero_vad  # noqa: E402
VAD = load_silero_vad(onnx=True)
base = vram()
threading.Thread(target=watch, daemon=True).start()
summary = {"key": KEY, "name": models.CATALOG[KEY]["name"], "vram_base_mb": base, "langs": {}}
rows = []
for lang, d in (("en", "en_us"), ("ja", "ja_jp")):
    if JA_ONLY and lang != "ja":
        continue
    refs = [json.loads(x) for x in open(ROOT / "cache" / "fleurs" / d / "ref.jsonl", encoding="utf-8")]
    files = [ROOT / "cache" / "fleurs" / d / "wav" / r["file"] for r in refs]
    hyps, det, el, dur, segs, dev, aligned, errs = run(files, lang)
    sep = "" if lang == "ja" else " "
    for r, h in zip(refs, hyps):
        rows.append({"set": "fleurs", "lang": lang, "file": r["file"], "ref": r["ref"], "hyp": sep.join(h)})
    e, n = (wer_counts if lang == "en" else cer_counts)(sep.join(r["ref"] for r in refs), sep.join(sep.join(h) for h in hyps))
    punct = sum(any(c in "。、？！.,?!" for c in (s.get("text") or "")) for s in segs)
    summary["langs"][lang] = {"metric": "WER" if lang == "en" else "CER", "score_pct": round(100 * e / n, 2), "detected": det,
                              "sec": round(el, 1), "rtf": round(el / dur, 3), "lines": len(segs), "lines_with_punct": punct,
                              "device": dev, **onset_stats(errs), **({"aligned_segments": aligned} if aligned is not None else {})}
    print(lang, summary["langs"][lang], flush=True)

if not JA_ONLY:
    un = json.load(open(ROOT / "tests" / "data" / "uncensored_set.json", encoding="utf-8"))["en"]
    hyps, *_ = run([ROOT / "cache" / "uncensored_wav" / f"{it['id']}.wav" for it in un], "un_en")
    kept = total = stars = 0
    whole = " ".join(" ".join(h) for h in hyps).lower()          # 낱말이 이웃 파일 구간에 붙어도 남아 있으면 '보존'
    for it, h in zip(un, hyps):
        h = " ".join(h)
        miss = [k for k in it["keep"] if k.lower() not in whole]
        kept, total, stars = kept + len(it["keep"]) - len(miss), total + len(it["keep"]), stars + ("*" in h)
        rows.append({"set": "uncensored", "lang": "en", "id": it["id"], "ref": it["text"], "hyp": h, "missing": miss})
    summary["uncensored_en"] = {"keep_words": total, "kept": kept, "kept_pct": round(100 * kept / total, 1), "asterisk_lines": stars}
summary["vram_peak_mb"] = peak[0]
print(json.dumps(summary, ensure_ascii=False), flush=True)
(OUT / f"asr2_{KEY}.summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
with open(OUT / f"asr2_{KEY}.jsonl", "w", encoding="utf-8") as f:
    for r in rows:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
