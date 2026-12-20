"""다른 위치 시험용 인식+번역 작업 파일(GUI 와 같은 형식). Portable 의 runtime 파이썬으로 실행 → 경로는 그 Portable 기준.
사용: python pipe_job.py <미디어> <이름표>"""
import json
import sys

from onmal import models, paths

media, tag = sys.argv[1], sys.argv[2]
job = {"mode": "all", "input": media, "src": None, "tgt": "ko", "asr": "qwen", "aligner": True, "device": "auto",
       "mt_model": str(models.path("hy-mt3-7b")), "mt_key": "hy-mt3-7b", "work": str(paths.CACHE / f"work_{tag}")}
jf = paths.CACHE / f"job_{tag}.json"
jf.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
print(jf)
