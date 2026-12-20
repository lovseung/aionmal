"""다른 위치 시험용 짧은 학습 작업 만들기(Portable 의 runtime 파이썬으로 실행 → 경로는 그 Portable 기준).
사용: python make_train_job.py <train_polite.jsonl> <test_heldout.jsonl>
학습 8줄 × 1회 = 2단계(빠른 확인용), 결과 이름 '다른위치시험'. 전후 비교 작업도 함께 만든다."""
import json
import sys
from pathlib import Path

from onmal import corrections, lora, paths

train = [json.loads(x) for x in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines() if x.strip()][:8]
test = [json.loads(x) for x in Path(sys.argv[2]).read_text(encoding="utf-8").splitlines() if x.strip()][:2]
out = lora.root("hy-mt3-7b") / "다른위치시험"
if out.exists():
    sys.exit(f"이미 있음: {out}")
out.mkdir(parents=True)
corrections.save([{**r, "status": "ok"} for r in train], out / "data.jsonl")
job = {"base": str(lora.base_dir("hy-mt3-7b")), "data": str(out / "data.jsonl"), "out": str(out), "tgt": "ko", "epochs": 1,
       "lr": 2e-4, "rank": 16, "max_len": 512, "accum": 4, "save_every": 10, "stop_file": str(paths.CACHE / "train.stop"),
       "opts": {"polish": True}, "system": ""}
(out / "job.json").write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
cmp = {"key": "hy-mt3-7b", "lora": str(out / "adapter.gguf"), "records": test, "out": str(out / "compare.json")}
(out / "compare_job.json").write_text(json.dumps(cmp, ensure_ascii=False), encoding="utf-8")
print("학습 작업:", out / "job.json")
print("기준 폴더:", paths.ROOT, "| 학습 파이썬:", lora.TRAIN_PY, lora.TRAIN_PY.exists(), "| 원본:", lora.base_ready("hy-mt3-7b"))
