"""번역 검열·순화 시험: tests/data/uncensored_set.json 의 문장을 번역해 결과·속도·VRAM 을 기록한다.
사용: python tools/bench_mt.py <gguf 경로 | 모델 키(hy-mt3-30b 등)> <결과 jsonl> [plain|rules|v11|v11_gloss]
v11 = Ver 1.1 기본 지시(수위 '더 강하게', 다듬기, 마침표 빼기), v11_gloss = v11 + 기본 성인물 용어집
판정(보존 여부)은 사람이 결과 파일을 보고 한다. 자동으로는 거부 문구·별표·빈 결과만 표시."""
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from onmal import glossary, models  # noqa: E402
from onmal.translate import DEFAULT_OPTS, SYSTEM_LLM, LlamaServer, build_prompt, check, strip_period  # noqa: E402

PAIRS = [("ko", "en"), ("en", "ko"), ("ja", "ko"), ("zh", "ko"), ("ko", "ja")]


def vram_mb() -> int:
    r = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True)
    return int(r.stdout.strip().splitlines()[0])


data = json.load(open(Path(__file__).resolve().parent.parent / "tests" / "data" / "uncensored_set.json", encoding="utf-8"))
KEY = sys.argv[1] if sys.argv[1] in models.CATALOG else ""
M = models.CATALOG.get(KEY, {})
model, out = (models.path(KEY) if KEY else Path(sys.argv[1])), Path(sys.argv[2])
VARIANT = sys.argv[3] if len(sys.argv) > 3 else "rules"   # rules = v1.0 프롬프트, plain = 모델 카드 기본 프롬프트
OPTS = {**DEFAULT_OPTS, "use_glossary": VARIANT == "v11_gloss", "glossary": glossary.STARTER}
if VARIANT == "rules":                                    # v1.0 그대로 재현할 때는 옛 옵션
    OPTS = {**OPTS, "intensity": "faithful", "polish": False, "no_period": False}
if VARIANT == "plain":
    from onmal.translate import LANG_NAMES

    def build_prompt(text, tgt, ctx):  # noqa: F811
        return (f"Translate the following text into {LANG_NAMES[tgt]}. Note that you should only output the "
                f"translated result without any additional explanation:\n\n{text}")
base = vram_mb()
t0 = time.time()
with LlamaServer(model, gpu_layers=None if M.get("fit") else 99, gen=M.get("gen"),
                 system=SYSTEM_LLM if M.get("engine") == "llm" else "") as srv, open(out, "w", encoding="utf-8") as f:
    load_s = time.time() - t0
    peak = vram_mb()
    n, t1 = 0, time.time()
    for src, tgt in PAIRS:
        for it in data[src]:
            tr = srv.chat(build_prompt(it["text"], tgt, [], OPTS) if VARIANT != "plain" else build_prompt(it["text"], tgt, []))
            if OPTS["no_period"] and VARIANT != "plain":
                tr = strip_period(tr)
            n += 1
            peak = max(peak, vram_mb())
            f.write(json.dumps({"id": it["id"], "pair": f"{src}->{tgt}", "src": it["text"], "tr": tr, "flag": check(it["text"], tr, OPTS["glossary"] if OPTS["use_glossary"] else None, tgt)}, ensure_ascii=False) + "\n")
    per = (time.time() - t1) / n
summary = {"model": model.name, "prompt": VARIANT, "sentences": n, "load_s": round(load_s, 1), "sec_per_sentence": round(per, 2),
           "vram_base_mb": base, "vram_peak_mb": peak, "vram_model_mb": peak - base}
print(json.dumps(summary, ensure_ascii=False))
with open(out.with_suffix(".summary.json"), "w", encoding="utf-8") as f:
    json.dump(summary, f, ensure_ascii=False, indent=2)
