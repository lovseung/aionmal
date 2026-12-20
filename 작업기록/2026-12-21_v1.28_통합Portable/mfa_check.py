"""MFA 정렬 실제 시험: 시험 음성 앞 3줄. 사용: python mfa_check.py <wav> <json>"""
import json, sys, time
import soundfile as sf
from onmal import sync, paths
wav, sr = sf.read(sys.argv[1], dtype="float32")
rows = json.load(open(sys.argv[2], encoding="utf-8"))[:3]
print("프로그램 폴더:", paths.ROOT)
print("MFA 준비:", sync.mfa_ready(), "| 실행 경로:", sync.mfa_root())
t = time.time()
res = sync.MFAAligner().align_many([(wav[int(a * sr):int(b * sr)], txt) for a, b, txt in rows], "en")
for (a, b, txt), r in zip(rows, res):
    print(f"  {txt[:30]}… → 낱말 {len(r) if r else 0}개, 첫 낱말 {r[0] if r else None}")
print(f"정렬 {sum(1 for r in res if r)}/{len(res)}줄, {time.time() - t:.0f}초")
cfg = (sync.mfa_root() / "mfa_data" / "global_config.yaml").read_text(encoding="utf-8")
print("설정 작업 폴더:", [l for l in cfg.splitlines() if l.startswith("temporary_directory")])
