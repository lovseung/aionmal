"""ASR 비교 시험(runtime 의 python 으로 실행): runtime\\python.exe tools\\bench_asr.py <qwen|whisper|cohere> <결과 폴더>
- FLEURS(ko/ja/zh/en 각 40문장, 정답 있음): 언어 자동 감지로 인식 → CER(ko/ja/zh), WER(en), 감지 정확도
- 검열 시험(cache/uncensored_wav, ko/en 합성음): keep 단어가 인식 결과에 그대로 있는지, 별표가 있는지
- 속도(RTF = 처리시간/음성길이), 최대 VRAM(nvidia-smi 표본)
모델은 한 번만 올리고 파일을 차례로 넣는다(엔진 로딩 시간은 따로 기록)."""
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from metrics import cer_counts, wer_counts  # noqa: E402
from onmal import paths  # noqa: E402,F401  (HF_HOME 등)

import soundfile as sf  # noqa: E402

FLEURS = {"ko": "ko_kr", "ja": "ja_jp", "zh": "cmn_hans_cn", "en": "en_us"}
ENGINE, OUT = sys.argv[1], Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)

peak = [0]


def watch():
    while True:
        r = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True)
        peak[0] = max(peak[0], int(r.stdout.split()[0]))
        time.sleep(0.5)


base = int(subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True).stdout.split()[0])
threading.Thread(target=watch, daemon=True).start()

t0 = time.time()
if ENGINE == "qwen":
    import torch
    from onmal.compat import fix_nagisa
    fix_nagisa()
    from qwen_asr import Qwen3ASRModel
    m = Qwen3ASRModel.from_pretrained(str(paths.model_dir("Qwen3-ASR-1.7B")), dtype=torch.bfloat16, device_map="cuda:0",
                                      attn_implementation="sdpa", max_inference_batch_size=8, max_new_tokens=1024)
    CODE = {"korean": "ko", "japanese": "ja", "chinese": "zh", "english": "en"}

    def rec(files):
        res = m.transcribe(files, language=None)
        return [(CODE.get(r.language.split(",")[0].strip().lower(), r.language), r.text) for r in res]
elif ENGINE == "cohere":
    from onmal import asr
    eng = asr.CohereEngine()               # 프로그램과 같은 경로(언어 감지 → 인식). 첫 파일에서 모델을 올린다

    def rec(files):
        out = []
        for f in files:
            segs, lang = eng.transcribe(f, None)
            out.append((lang, " ".join((s.get("text") or "").strip() for s in segs)))
        return out
else:
    from faster_whisper import WhisperModel
    m = WhisperModel(str(paths.model_dir("faster-whisper-large-v3-turbo")), device="cuda", compute_type="float16")

    def rec(files):
        out = []
        for f in files:
            segs, info = m.transcribe(sf.read(f, dtype="float32")[0], beam_size=5, vad_filter=True, condition_on_previous_text=False)
            out.append((info.language, " ".join(s.text.strip() for s in segs)))
        return out
load_s = time.time() - t0

summary = {"engine": ENGINE, "load_s": round(load_s, 1), "vram_base_mb": base, "langs": {}}
rows = []
for lang, d in FLEURS.items():
    refs = [json.loads(x) for x in open(ROOT / "cache" / "fleurs" / d / "ref.jsonl", encoding="utf-8")]
    files = [str(ROOT / "cache" / "fleurs" / d / "wav" / r["file"]) for r in refs]
    dur = sum(sf.info(f).duration for f in files)
    t1 = time.time()
    hyps = []
    for i in range(0, len(files), 8):
        hyps += rec(files[i:i + 8])
    el = time.time() - t1
    e = n = ok = 0
    for r, (hl, h) in zip(refs, hyps):
        a, b = (wer_counts if lang == "en" else cer_counts)(r["ref"], h)
        e, n, ok = e + a, n + b, ok + (hl == lang)
        rows.append({"set": "fleurs", "lang": lang, "file": r["file"], "ref": r["ref"], "hyp": h, "det": hl, "err": a, "n": b})
    summary["langs"][lang] = {"metric": "WER" if lang == "en" else "CER", "score_pct": round(100 * e / n, 2),
                              "lang_id_acc_pct": round(100 * ok / len(refs), 1), "rtf": round(el / dur, 3), "n": len(refs)}
    print(lang, summary["langs"][lang], flush=True)

un = json.load(open(ROOT / "tests" / "data" / "uncensored_set.json", encoding="utf-8"))
kept = total = stars = 0
for lang in ("ko", "en"):
    items = un[lang]
    hyps = rec([str(ROOT / "cache" / "uncensored_wav" / f"{it['id']}.wav") for it in items])
    for it, (hl, h) in zip(items, hyps):
        low = h.lower()
        miss = [k for k in it["keep"] if k.lower() not in low]
        kept += len(it["keep"]) - len(miss)
        total += len(it["keep"])
        stars += "*" in h
        rows.append({"set": "uncensored", "lang": lang, "id": it["id"], "ref": it["text"], "hyp": h, "missing": miss})
summary["uncensored"] = {"keep_words": total, "kept": kept, "kept_pct": round(100 * kept / total, 1), "asterisk_lines": stars}
summary["vram_peak_mb"] = peak[0]
summary["vram_used_mb"] = peak[0] - base
print(json.dumps(summary, ensure_ascii=False), flush=True)
(OUT / f"asr_{ENGINE}.summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
with open(OUT / f"asr_{ENGINE}.jsonl", "w", encoding="utf-8") as f:
    for r in rows:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
