"""기존 Portable 을 현재 버전(전부 포함 판)으로 덮어써 갱신. 빌드 스크립트(installer/build.py)와 같은 목록을 쓴다.
- 새 파일·바뀐 파일만 복사. 크기·내용이 같은데 날짜만 다른 파일은 복사하지 않고 날짜만 맞춤(VERIFIED 는 해시 대조를 끝낸 큰 파일).
- 현재 버전에 없는 옛 파일은 실제로 지움(사용자 지시 2026-12-21). 사용자 자료(config·cache·logs·output·models/lora)·MFA 작업 폴더·실행 캐시(__pycache__)는 그대로.
사용: python portable_sync.py <작업폴더> <portable폴더> [--apply]"""
import filecmp
import os
import shutil
import sys
from collections import Counter
from pathlib import Path

VERIFIED = {"Qwen4-35B-A3B-Uncensored-AD-IQ4_XS-00001-of-00002.gguf", "Qwen4-35B-A3B-Uncensored-AD-IQ4_XS-00002-of-00002.gguf"}
os.environ["ONMAL_BUNDLE"] = "all"
ROOT, P = Path(sys.argv[1]), Path(sys.argv[2])
APPLY = "--apply" in sys.argv
sys.path[:0] = [str(ROOT), str(ROOT / "installer")]
import build  # noqa: E402
from onmal import models  # noqa: E402

KEEP = {"cache", "logs", "config", "output"}
KEEP2 = {("models", "lora"), ("tools", "mfa")}    # 사용자 학습 결과, MFA 가 실행 중 만드는 작업 폴더(mfa_data) — 지우지 않음


def kept(r):
    return r.parts[0] in KEEP or tuple(r.parts[:2]) in KEEP2 and not (r.parts[:2] == ("tools", "mfa") and r in want)
want = {}


def add(rel: str):
    src = ROOT / rel
    if src.is_file():
        want[Path(rel)] = src
        return
    for f in src.rglob("*"):
        if f.is_file() and "__pycache__" not in f.parts:
            want[Path(rel) / f.relative_to(src)] = f


for d in build.INCLUDE_DIRS + build.INCLUDE_FILES + build.INCLUDE_DOCS + build.FULL_EXTRA + ["StacyOnmalAI.exe"]:
    add(d)
for k in models.bundle_keys():
    src = ROOT / "models" / models.CATALOG[k]["dir"]
    for f in src.rglob("*"):
        if f.is_file() and not set(f.relative_to(src).parts) & build.MODEL_SKIP:
            want[Path("models") / models.CATALOG[k]["dir"] / f.relative_to(src)] = f

have = {f.relative_to(P) for f in P.rglob("*") if f.is_file()}
new = [r for r in want if r not in have]
chg = [r for r in want if r in have and ((P / r).stat().st_size != want[r].stat().st_size
                                         or int((P / r).stat().st_mtime) != int(want[r].stat().st_mtime))]
same = []
for r in chg:
    if (P / r).stat().st_size != want[r].stat().st_size:
        continue
    if want[r].stat().st_size < 200 << 20:
        if filecmp.cmp(P / r, want[r], shallow=False):
            same.append(r)
    elif r.name in VERIFIED:
        same.append(r)
chg = [r for r in chg if r not in same]
stale = sorted(r for r in have if r not in want and not kept(r) and "__pycache__" not in r.parts)
gb = lambda rs, f: sum(f(r).stat().st_size for r in rs) / 2**30  # noqa: E731
print(f"새로 넣을 파일 {len(new)}개 {gb(new, lambda r: want[r]):.2f}GB · 바뀐 파일 {len(chg)}개 {gb(chg, lambda r: want[r]):.2f}GB · "
      f"날짜만 다른 같은 파일 {len(same)}개 · 이번 버전에 없는 옛 파일 {len(stale)}개 {gb(stale, lambda r: P / r):.2f}GB")
print("  새 파일 위치:", Counter(str(Path(*r.parts[:3])) for r in new).most_common(10))
print("  옛 파일:", [str(r) for r in stale[:15]])
if APPLY:
    for r in same:
        os.utime(P / r, (want[r].stat().st_atime, want[r].stat().st_mtime))
    for r in stale:                       # 목록에 든 파일만 하나씩(와일드카드 안 씀)
        (P / r).unlink()
    done = 0
    for r in new + chg:
        (P / r).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(want[r], P / r)
        done += 1
        if done % 2000 == 0:
            print(f"  복사 {done}/{len(new) + len(chg)}", flush=True)
    for d in sorted((x for x in P.rglob("*") if x.is_dir()), key=lambda x: -len(x.parts)):
        if not kept(d.relative_to(P)) and not any(d.iterdir()):
            d.rmdir()
    have = {f.relative_to(P) for f in P.rglob("*") if f.is_file()}
    bad = [r for r in want if r not in have or (P / r).stat().st_size != want[r].stat().st_size]
    extra = [r for r in have if r not in want and not kept(r) and "__pycache__" not in r.parts]
    print(f"확인: 빠지거나 크기 다른 파일 {len(bad)}개 · 이번 버전에 없는 파일 {len(extra)}개 · 지운 옛 파일 {len(stale)}개")
