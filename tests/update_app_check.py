"""프로그램(코드) 업데이트 시험(인터넷 불필요): 시험용 프로그램 폴더 사본에서
① 업데이트 정보 읽기·새 버전 감지 ② 받은 파일 손상 거부 ③ 버전 불일치 거부 ④ 적용·이전 코드 보관 ⑤ 되돌리기 를 확인한다.
사용: runtime\\python.exe tests\\update_app_check.py"""
import hashlib
import json
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from onmal import paths, update  # noqa: E402

base = ROOT / "cache" / "update_app_test"
if base.exists():
    shutil.rmtree(base)
fake_root = base / "program"
shutil.copytree(ROOT / "onmal", fake_root / "onmal", ignore=shutil.ignore_patterns("__pycache__"))
paths.ROOT, paths.CACHE = fake_root, base / "cache"


def make_zip(name: str, version: str) -> dict:
    src = base / f"src_{name}"
    shutil.copytree(ROOT / "onmal", src / "onmal", ignore=shutil.ignore_patterns("__pycache__"))
    v = src / "onmal" / "version.py"
    v.write_text(v.read_text(encoding="utf-8").replace('VERSION = "1.0"', f'VERSION = "{version}"'), encoding="utf-8")
    z = base / f"{name}.zip"
    with zipfile.ZipFile(z, "w") as zf:
        for f in (src / "onmal").rglob("*"):
            zf.write(f, f.relative_to(src).as_posix())
    return {"url": z.as_uri(), "sha256": hashlib.sha256(z.read_bytes()).hexdigest(), "size": z.stat().st_size}


good = make_zip("good", "1.1")
info_file = base / "onmal_update.json"
info_file.write_text(json.dumps({"app": {"version": "1.1", "date": "2026-12-20", "notes": ["시험용 변경 사항"], "code_zip": good}},
                                ensure_ascii=False), encoding="utf-8")
app = update.check_app(update.fetch_update_info(info_file.as_uri()))
assert app and app["version"] == "1.1"
print(f"① 업데이트 정보 읽기: 새 버전 {app['version']}, 변경 사항 {app['notes']}")


def ver():
    return (fake_root / "onmal" / "version.py").read_text(encoding="utf-8").split('VERSION = "')[1].split('"')[0]


for label, broken in (("② 손상 파일", dict(good, sha256="0" * 64)), ("③ 버전 불일치", make_zip("wrongver", "1.2"))):
    try:
        update.apply_code_update(dict(app, code_zip=broken), log=lambda m: None)
        print(label, "실패: 받아들임")
        sys.exit(1)
    except RuntimeError as e:
        assert ver() == "1.0" and not (fake_root / "_backup").exists()
        print(f"{label} 거부: '{e}' → 기존 코드(1.0) 그대로")

backup = update.apply_code_update(app, log=lambda m: print("   ", m))
assert ver() == "1.1" and (backup / "version.py").exists()
print(f"④ 적용: 코드 버전 1.0 → {ver()}, 이전 코드 보관 {backup.name}")
update.rollback_code(backup)
assert ver() == "1.0"
print("⑤ 되돌리기: 1.0 으로 복구 확인")
none = update.check_app({"app": {"version": "1.0"}})
assert none is None
print("⑥ 같은 버전이면 업데이트 없음으로 판단")
shutil.rmtree(base)
print("프로그램 업데이트 시험: 모두 통과")
