"""맞춤 학습(LoRA) 전후 비교: 같은 줄을 원본 GGUF 모델과 학습 결과를 붙인 모델로 번역(프로그램과 같은 translate_segments 경로).
실행: runtime\\python.exe -m onmal.lora_eval <job.json>   job: {"key": 번역 모델 키, "lora": 학습 결과 gguf, "records": [...], "out": 결과 json}
닮은 정도 = 번역이 사용자가 고친 번역(final)과 글자 단위로 얼마나 같은지(0~1, difflib). 존댓말 비율은 시험 자료용."""
from __future__ import annotations

import difflib
import json
import re
import sys
import time
from pathlib import Path


def polite(t: str) -> bool:
    return bool(re.search(r"(요|니다|세요|죠)$", re.sub(r"[\s.!?,…~]+$", "", t or "")))


def like(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, "".join((a or "").split()), "".join((b or "").split())).ratio()


def translate(recs: list[dict], key: str, lora: str = "", progress=None) -> tuple[list[str], float]:
    from . import models
    from .translate import SYSTEM_LLM, LlamaServer, translate_segments
    segs = [{"start": i * 5, "end": i * 5 + 2, "text": r["src"], "lang": r.get("lang", "")} for i, r in enumerate(recs)]
    m = models.CATALOG[key]
    t0 = time.time()
    with LlamaServer(models.path(key), gpu_layers=None if m.get("fit") else 99, gen=m.get("gen"), lora=lora,
                     system=SYSTEM_LLM if m.get("engine") == "llm" else "") as srv:
        load = time.time() - t0
        translate_segments(srv, segs, recs[0].get("tgt") or "ko", opts={"polish": True, "use_glossary": False}, progress=progress)
    return [s.get("tr", "") for s in segs], round(load, 1)


def compare(recs: list[dict], key: str, lora: str, emit=lambda **k: None) -> dict:
    emit(t="stage", stage="before")
    before, lb = translate(recs, key, "", lambda d, n: emit(t="progress", stage="before", done=d, total=n))
    emit(t="stage", stage="after")
    after, la = translate(recs, key, lora, lambda d, n: emit(t="progress", stage="after", done=d, total=n))
    rows = [{"lang": r.get("lang", ""), "src": r["src"], "final": r.get("final", ""), "before": b, "after": a,
             "like_before": round(like(b, r.get("final", "")), 3), "like_after": round(like(a, r.get("final", "")), 3)}
            for r, b, a in zip(recs, before, after)]
    n = max(len(rows), 1)
    return {"model": key, "lora": Path(lora).parent.name, "n": len(rows), "rows": rows, "load_sec": {"before": lb, "after": la},
            "like_before": round(sum(x["like_before"] for x in rows) / n, 3), "like_after": round(sum(x["like_after"] for x in rows) / n, 3),
            "polite_before": sum(polite(x["before"]) for x in rows), "polite_after": sum(polite(x["after"]) for x in rows)}


if __name__ == "__main__":
    import traceback

    def emit(**kw):
        print(json.dumps(kw, ensure_ascii=False), flush=True)
    try:
        job = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
        res = compare(job["records"], job["key"], job["lora"], emit)
        if job.get("out"):
            Path(job["out"]).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        emit(t="result", **res)
    except Exception as e:  # noqa: BLE001
        emit(t="error", msg=str(e), trace=traceback.format_exc())
        sys.exit(1)
