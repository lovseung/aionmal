"""모델 업데이트 실제 시험(인터넷 필요, 수동 실행): 실제 모델 폴더는 건드리지 않고 시험용 사본에서
① 새 버전 감지 ② 바뀐 파일만 받기·검사·교체·이전 버전 보관 ③ 받은 파일이 손상되면 기존 폴더 유지 ④ 되돌리기 를 확인한다.
사용: runtime\\python.exe tests\\update_model_check.py"""
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from onmal import models, paths, update  # noqa: E402

KEY = "whisper-turbo"
src = paths.model_dir(models.CATALOG[KEY]["dir"])
test = ROOT / "cache" / "update_test" / "models"
if test.exists():
    shutil.rmtree(test)
d = test / models.CATALOG[KEY]["dir"]
d.mkdir(parents=True)
for f in update.model_files(src) + list((src / ".cache").rglob("*")) + [src / "manifest.json"]:
    if f.is_file():
        rel = f.relative_to(src)
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        if f.stat().st_size > 50 << 20:
            os.link(f, d / rel)                    # 큰 파일은 하드링크(시험 코드는 큰 파일을 수정하지 않음)
        else:
            shutil.copy2(f, d / rel)               # 작은 파일은 복사본(내용을 일부러 바꾼다)
paths.MODELS_W = test                              # 업데이트가 시험 폴더에서만 일어나게
real_rev = json.loads((d / "manifest.json").read_text(encoding="utf-8"))["revision"]
man = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
man["revision"] = "0" * 40                         # 옛 버전인 척
json.dump(man, open(d / "manifest.json", "w", encoding="utf-8"))
(d / "config.json").write_text('{"손상": true}', encoding="utf-8")
assert paths.model_dir(models.CATALOG[KEY]["dir"]) == d
print("① 무결성 검사(빠름):", update.verify(KEY) or "정상")

upd = update.check_model(KEY)
assert upd and upd["revision"] == real_rev, upd
print(f"② 새 버전 감지: {upd['current']} → {upd['new']}, 받을 파일 {len(upd['files'])}개 {upd['size'] / 1024:.0f}KB, 변경 사항 {upd['notes'][:2]}")

# ③ 받은 파일이 손상된 경우: 예상 해시를 일부러 틀리게 → 예외, 기존 폴더 그대로
bad = json.loads(json.dumps(upd))
bad["files"][0]["sha256"] = "f" * 64
bad["files"][0]["size"] = bad["files"][0]["size"]
before = sorted(p.name for p in d.iterdir())
try:
    for f in bad["files"]:
        f["sha256"] = f["sha256"] or "f" * 64
    update.apply_model_update(KEY, bad, log=lambda m: None)
    print("③ 실패: 손상 파일을 받아들임")
    sys.exit(1)
except RuntimeError as e:
    left = sorted(p.name for p in d.iterdir())
    staging = list((test / "_staging").glob("*")) if (test / "_staging").exists() else []
    assert left == before and not staging and json.loads((d / "manifest.json").read_text(encoding="utf-8"))["revision"] == "0" * 40
    print(f"③ 손상 파일 거부: '{e}' → 기존 폴더 그대로, 임시 폴더 정리됨")

backup = update.apply_model_update(KEY, upd, log=lambda m: print("   ", m))
now = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
full = update.verify(KEY, full=True)
assert now["revision"] == real_rev and not full and backup.exists() and backup.parent.name == "_backup"
assert json.loads((d / "config.json").read_text(encoding="utf-8")) != {"손상": True}
print(f"④ 업데이트 적용: 커밋 {now['revision'][:8]}, 전체 해시 검사 {full or '통과'}, 손상됐던 config.json 복구, 이전 버전 보관 {backup.name}")

update.rollback_model(KEY, backup, log=lambda m: print("   ", m))
back = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
assert back["revision"] == "0" * 40
print("⑤ 되돌리기: 이전 버전(시험용 옛 커밋)으로 복구 확인")
shutil.rmtree(test.parent)
print("모델 업데이트 시험: 모두 통과")
