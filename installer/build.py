"""배포 빌드: python installer/build.py [portable|setup|release|code|all]  (code = 프로그램 코드만 바뀐 업데이트 릴리스)
1) HoDol_Onmal_AI_v<버전>.exe 컴파일(버전 정보 포함)  2) dist/Portable/HoDol_Onmal_AI_v<버전>_Portable(기본 AI 모델 포함, 모두 실제 복사)
3) dist/Setup 설치 프로그램(2GB 이하 조각)  4) release: GitHub 릴리스용 파일(dist/Release/v<버전>)
   - Portable: 따로 풀리는 zip 여러 개(각 1.9GB 이하) + 2GB 넘는 모델 파일은 1.9GB 조각 + 복원 스크립트
   - 모든 파일의 SHA256SUMS.txt, 업데이트 정보 onmal_update.json
버전은 onmal/version.py 에서만 읽는다. 이미 같은 버전 폴더가 있으면 덮어쓰지 않고 중단한다.
모델은 빌드 전에 원본 해시로 전부 검사하고, 손상이 있으면 빌드를 멈춘다.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from onmal.version import APP_NAME, AUTHOR, DIST_ID, EXE, VERSION  # noqa: E402

CSC = r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
ISCC = r"C:\Program Files\Inno Setup 7\ISCC.exe"
# ONMAL_BUNDLE=all: 배포 가능한 모델을 모두 넣은 Portable(작업 폴더 보관용, 약 93GB). GitHub 에는 기본 묶음만 올린다.
FULL = os.environ.get("ONMAL_BUNDLE") == "all"
PORTABLE = ROOT / "dist" / "Portable" / f"{DIST_ID}_v{VERSION}_Portable{'_Full' if FULL else ''}"
# 배포에 넣는 항목(개발용 파일 제외). runtime/bin 은 통째로 복사, AI 모델은 models.bundle_keys() 만 copy_models 가 넣는다
# (사용자 결정 2026-12-14: 모든 배포 패키지에 모델 포함, 설치 직후 인터넷 없이 동작).
INCLUDE_DIRS = ["onmal", "runtime", "bin"]
MODEL_SKIP = {"_backup", "_staging"}      # 프로그램 안 업데이트가 만드는 보관·임시 폴더는 배포에 넣지 않는다
INCLUDE_FILES = ["README.md", "CHANGELOG.md", "USER_GUIDE.md", "installer/setup_train.py", "docs/번역지시문_활용가이드.pdf"]   # 맞춤 학습 환경 만들기(설명서 6-10)
INCLUDE_DOCS = ["docs/guide_images"]
# 전부 포함 판(ONMAL_BUNDLE=all, 개인용·GitHub 에 안 올림)에만: 맞춤 학습 환경(내장 파이썬)·학습용 원본 모델·MFA(실행 환경·모델 자료).
# 모두 프로그램 폴더 기준 상대 경로로 동작(다른 PC 로 복사해도 설정 없이). MFA 설치 도구(miniforge3)와 MFA 임시 작업 폴더는 넣지 않는다.
FULL_EXTRA = ["tools/train/python", "tools/train/llama.cpp-b13171", "tools/mfa/envs", "tools/mfa/mfa_data/pretrained_models",
              "tools/mfa/mfa_data/extracted_models", "tools/mfa/mfa_data/global_config.yaml", "models/train_base"]


def build_exe(dest: Path) -> Path:
    """csc.exe 는 ANSI 프로그램이라 '▶' 같은 문자가 든 경로를 못 읽는다 → ASCII 임시 폴더에서 컴파일."""
    v4 = VERSION + ".0"
    with tempfile.TemporaryDirectory(prefix="onmal_build_") as td:
        shutil.copy(ROOT / "launcher" / "launcher.cs", Path(td) / "launcher.cs")
        shutil.copy(ROOT / "onmal" / "assets" / "app.ico", Path(td) / "app.ico")
        (Path(td) / "info.cs").write_text(
            "using System.Reflection;\n"
            f'[assembly: AssemblyTitle("{APP_NAME}")]\n[assembly: AssemblyProduct("{APP_NAME}")]\n[assembly: AssemblyCompany("{AUTHOR}")]\n'
            f'[assembly: AssemblyVersion("{v4}")]\n[assembly: AssemblyFileVersion("{v4}")]\n', encoding="utf-8")
        out = Path(td) / EXE
        subprocess.run([CSC, "-nologo", "-target:winexe", "-codepage:65001", "-reference:System.Windows.Forms.dll",
                        f"-win32icon:{Path(td) / 'app.ico'}", f"-out:{out}", str(Path(td) / "launcher.cs"), str(Path(td) / "info.cs")], check=True)
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copy(out, dest / out.name)
        return dest / out.name


def build_portable() -> None:
    if PORTABLE.exists():
        sys.exit(f"이미 있음(덮어쓰지 않음): {PORTABLE}\n버전을 올리거나 기존 폴더를 날짜·시각을 붙여 보관한 뒤 다시 실행하세요.")
    PORTABLE.mkdir(parents=True)
    for d in INCLUDE_DIRS:
        copy_tree(ROOT / d, PORTABLE / d)
    for f in INCLUDE_FILES:
        (PORTABLE / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / f, PORTABLE / f)
    for d in INCLUDE_DOCS + (FULL_EXTRA if FULL else []):
        if (ROOT / d).is_dir():
            copy_tree(ROOT / d, PORTABLE / d)
        else:
            (PORTABLE / d).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / d, PORTABLE / d)
    for d in ("logs", "output", "config", "cache"):
        (PORTABLE / d).mkdir(exist_ok=True)
    copy_models(PORTABLE / "models")
    shutil.copy2(build_exe(PORTABLE), PORTABLE / "onmal" / "launcher.exe")      # 켤 때 옛 이름의 실행 파일과 바로 가기를 정리하는 데 쓴다
    print("Portable 완료:", PORTABLE)


def copy_tree(src: Path, dst: Path) -> None:
    """폴더를 실제 파일로 복사한다(__pycache__ 제외). 하드링크는 쓰지 않는다:
    배포 폴더는 작업 폴더와 파일을 공유하지 않고 혼자 실행되어야 한다(사용자 결정 2026-12-15)."""
    for f in src.rglob("*"):
        if not f.is_file() or "__pycache__" in f.parts:
            continue
        out = dst / f.relative_to(src)
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, out)


def check_models() -> None:
    """빌드 전에 모든 모델을 원본 해시로 검사(손상된 모델을 배포하지 않기 위해)."""
    from onmal import models, update
    for key in models.bundle_keys():
        m = models.CATALOG[key]
        bad = update.verify(key, full=True)
        if bad:
            sys.exit(f"모델 검사 실패 — 빌드를 멈춥니다: {m['name']}: {bad[:3]}")
        print(f"모델 검사 통과: {m['name']}")


def copy_models(dest: Path) -> None:
    """models/ 의 배포 모델(models.bundle_keys())을 배포 폴더로 실제 복사(하드링크 안 씀)."""
    from onmal import models
    check_models()
    for m in (models.CATALOG[k] for k in models.bundle_keys()):
        src = ROOT / "models" / m["dir"]
        for f in sorted(p for p in src.rglob("*") if p.is_file()):
            rel = f.relative_to(src)
            if set(rel.parts) & MODEL_SKIP:
                continue
            out = dest / m["dir"] / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, out)
    n = sum(1 for p in dest.rglob("*") if p.is_file())
    size = sum(p.stat().st_size for p in dest.rglob("*") if p.is_file())
    print(f"모델 {len(models.bundle_keys())}개 넣음: 파일 {n}개, {size / 2**30:.2f}GB")


def build_setup() -> None:
    if FULL:
        sys.exit("전부 포함 묶음(ONMAL_BUNDLE=all)은 Portable 만 만듭니다(설치 프로그램·GitHub 는 기본 묶음).")
    if not PORTABLE.exists():
        sys.exit("먼저 portable 을 빌드하세요.")
    (ROOT / "dist" / "Setup").mkdir(parents=True, exist_ok=True)
    subprocess.run([ISCC, "/Q", f"/DAppVer={VERSION}", f"/DSrcDir={PORTABLE}", f"/DIconFile={ROOT / 'onmal' / 'assets' / 'app.ico'}",
                    str(ROOT / "installer" / f"{DIST_ID}.iss")], check=True, cwd=ROOT / "installer")
    print("Setup 완료:", ROOT / "dist" / "Setup")


RUNTIME_DATA = {"cache", "logs", "config", "output", "_update", "_backup"}      # 실행 중 생기는 폴더: 배포에 넣지 않음
PART_LIMIT = 1_900_000_000      # zip 한 개·조각 한 개의 원본 크기 상한(GitHub 파일당 2GB 제한 안전)


def sha256(f: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(f, "rb") as fp:
        while b := fp.read(8 << 20):
            h.update(b)
    return h.hexdigest()


def build_release() -> None:
    """GitHub 릴리스 파일: Portable zip·조각, Setup(.exe + .bin 조각), 복원·검사 스크립트, SHA256SUMS.txt, onmal_update.json."""
    import json
    if FULL:
        sys.exit("전부 포함 묶음은 GitHub 에 올리지 않습니다(기본 묶음으로 release 를 만드세요).")
    if not PORTABLE.exists():
        sys.exit("먼저 portable 을 빌드하세요.")
    out = ROOT / "dist" / "Release" / f"v{VERSION}"
    info = pack_parts(PORTABLE, out)
    setup = sorted((ROOT / "dist" / "Setup").glob(f"{DIST_ID}_Setup_v{VERSION}*"))
    if not setup:
        sys.exit("먼저 setup 을 빌드하세요.")
    # Setup 파일은 Release 폴더로 복사하지 않고 dist/Setup 에서 바로 올린다(같은 20GB 를 두 번 쓰지 않기 위해, 하드링크도 안 씀)
    info["setup_files"] = [f.name for f in setup if f.suffix == ".exe"] + [f.name for f in setup if f.suffix != ".exe"]
    (out / "restore_manifest.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    # PowerShell 5.1 은 BOM 없는 UTF-8 의 한글을 깨뜨리므로 BOM 을 붙여 둔다
    ps1 = (ROOT / "installer" / "restore_portable.ps1").read_text(encoding="utf-8")
    (out / "restore_portable.ps1").write_text(ps1, encoding="utf-8-sig")
    run = '@echo off\r\npowershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0restore_portable.ps1" {}\r\n'
    (out / "1_check_download.bat").write_bytes(run.format("-CheckOnly").encode("ascii"))
    (out / "2_restore_portable.bat").write_bytes(run.format("").encode("ascii"))
    (out / "onmal_update.json").write_text(json.dumps({
        "app": {"version": old_number(VERSION), "date": __import__("onmal.version", fromlist=["x"]).RELEASE_DATE,
                "notes": notes(), "page": f"https://github.com/lovseung/aionmal/releases/tag/v{VERSION}"}},
        ensure_ascii=False, indent=1), encoding="utf-8")
    files = sorted([f for f in out.iterdir() if f.is_file() and f.name != "SHA256SUMS.txt"] + setup, key=lambda f: f.name)
    sums = [f"{sha256(f)} *{f.name}" for f in files]
    (out / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="utf-8")
    files = list(out.iterdir()) + setup
    big = [f for f in files if f.stat().st_size >= 2 * 1024**3]
    if big:
        sys.exit(f"2GB 넘는 릴리스 파일이 있습니다: {[f.name for f in big]}")
    total = sum(f.stat().st_size for f in files)
    print(f"릴리스 파일 {len(files)}개(Setup {len(setup)}개는 dist/Setup 에서 올림), 합계 {total / 2**30:.2f}GB, 가장 큰 파일 "
          f"{max(f.stat().st_size for f in files) / 2**30:.2f}GB → {out}")


def old_number(v: str) -> str:
    """업데이트 정보에 적는 예전 번호: 1.3.3 → 1.33. 1.29~1.32 가 새 버전으로 알아보게 한다(1.32 처럼 이미 두 자리면 그대로)."""
    return "".join(v.rsplit(".", 1)) if v.count(".") == 2 else v


def history() -> list[dict]:
    """CHANGELOG.md 의 버전별 '- '(주요)·'  - '(자세한 내역) 줄. 업데이트 안내 창이 지금 버전보다 새 것만 골라 보여 준다."""
    import re
    out = []
    for part in ("\n" + (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")).split("\n## Ver ")[1:]:
        ver, date = re.match(r"([\d.]+) \(([\d-]+)\)", part).groups()
        lines = [ln.replace("**", "").replace("`", "") for ln in part.splitlines() if ln.startswith(("- ", "  - "))]
        out.append({"version": old_number(ver), "date": date, "changes": [(ln if ln.startswith(" ") else ln[2:])[:300] for ln in lines]})
    return out


FULL_TAG = "v1.29"      # 전체 파일(모델·실행 환경)을 마지막으로 낸 버전의 태그. 전체를 새로 내면 함께 바꾼다


def runtime_changed() -> bool:
    """전체 파일을 낸 뒤로 실행 환경 목록(requirements*.txt)이 바뀌었는지. git 이 답하지 못해도 바뀐 것으로 본다."""
    return subprocess.run(["git", "diff", "--quiet", FULL_TAG, "--", "requirements*.txt"], cwd=ROOT).returncode != 0


def build_code() -> None:
    """프로그램 코드만 바뀐 릴리스: code zip + onmal_update.json + SHA256SUMS.txt. 모델·실행 환경은 그대로라 받지 않는다.
    환경변수 ONMAL_TEST_VERSION·ONMAL_TEST_URL: 버전 번호·주소만 다른 업데이트 시험용(cache/ 에 만듦, 배포하지 않음)."""
    import json
    import zipfile
    if runtime_changed():
        sys.exit(f"requirements*.txt 가 {FULL_TAG} 와 다릅니다. 실행 환경이 바뀐 버전은 코드만 낼 수 없으니 전체 파일을 내세요.")
    ver = os.environ.get("ONMAL_TEST_VERSION") or VERSION
    test = ver != VERSION
    out = ROOT / "cache" / "update_test" / f"v{ver}" if test else ROOT / "dist" / "Release" / f"v{ver}"
    if out.exists():
        sys.exit(f"이미 있음(덮어쓰지 않음): {out}")
    out.mkdir(parents=True)
    z = out / f"{DIST_ID}_v{ver}_code.zip"
    with tempfile.TemporaryDirectory() as td, zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted((ROOT / "onmal").rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts:
                data = f.read_bytes()
                if test and f.name == "version.py":
                    data = data.replace(f'"{VERSION}"'.encode(), f'"{ver}"'.encode())
                if f.name == "version.py":      # 1.29~1.32 는 처음 나오는 VERSION 줄이 안내된 번호와 글자까지 같아야 받아들인다. 실제 값은 바로 뒤 줄
                    data = data.replace(b"VERSION = ", f'VERSION = "{old_number(ver)}"\nVERSION = '.encode(), 1)
                zf.writestr(f.relative_to(ROOT).as_posix(), data)
        zf.write(build_exe(Path(td)), "onmal/launcher.exe")
    url = os.environ.get("ONMAL_TEST_URL") or f"https://github.com/lovseung/aionmal/releases/download/v{ver}/"
    from onmal.version import RELEASE_DATE
    app = {"version": old_number(ver), "date": RELEASE_DATE, "notes": notes(), "history": history(),
           "page": f"https://github.com/lovseung/aionmal/releases/tag/v{ver}",
           "code_zip": {"url": url + z.name, "size": z.stat().st_size, "sha256": sha256(z)}}
    if test:
        app["history"].insert(0, {"version": old_number(ver), "date": RELEASE_DATE, "changes": ["시험용 변경 사항", "  - 시험용 자세한 내역"]})
    (out / "onmal_update.json").write_text(json.dumps({"app": app}, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "SHA256SUMS.txt").write_text("".join(f"{sha256(f)} *{f.name}\n" for f in sorted(out.glob("*[pn]"))), encoding="utf-8")
    if not test:                      # 작업 폴더의 개발용 실행 파일도 이름의 버전을 맞춘다
        for f in ROOT.glob(f"{DIST_ID}_v*.exe"):
            f.unlink()
        build_exe(ROOT)
    print("코드 릴리스 완료:", out)


def notes() -> list[str]:
    """CHANGELOG.md 에서 이번 버전의 '- ' 항목 첫 줄들을 업데이트 안내용으로 뽑는다."""
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8").split(f"## Ver {VERSION}", 1)[-1].split("\n## Ver ", 1)[0]
    return [ln[2:].replace("**", "").rstrip(":")[:120] for ln in text.splitlines() if ln.startswith("- ")][:12]


def pack_parts(src: Path, out: Path, top: str = "") -> dict:
    """src 폴더를 독립 zip 여러 개(각 1.9GB 이하)로. 1.9GB 넘는 파일은 zip 에 넣지 않고 조각(.partNNN)으로 나눈다.
    돌려주는 dict 는 복원 스크립트가 쓰는 restore_manifest.json 내용이다.
    이전 버전 보관본에도 쓴다: python installer/build.py pack <폴더> <출력폴더> [압축 안 최상위 이름]"""
    import zipfile
    if out.exists():
        sys.exit(f"이미 있음(덮어쓰지 않음): {out}")
    out.mkdir(parents=True)
    top = top or src.name
    # 실행 시험 중 생긴 캐시·로그·설정과 모델 업데이트 보관·임시 폴더는 배포에 넣지 않는다
    files = sorted(p for p in src.rglob("*") if p.is_file() and p.relative_to(src).parts[0] not in RUNTIME_DATA
                   and not set(p.relative_to(src).parts) & MODEL_SKIP and "__pycache__" not in p.parts)
    big = [f for f in files if f.stat().st_size > PART_LIMIT]
    small = [f for f in files if f not in big]
    parts, cur, size = [], [], 0
    for f in small:
        n = f.stat().st_size
        if cur and size + n > PART_LIMIT:
            parts.append(cur); cur, size = [], 0
        cur.append(f); size += n
    parts.append(cur)
    info = {"top": top, "zips": [], "big_files": []}
    for i, group in enumerate(parts, 1):
        z = out / f"{top}_part{i}of{len(parts)}.zip"
        # 이미 압축된 모델 파일은 저장만(시간 절약), 나머지는 압축
        with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as zf:
            for f in group:
                ct = zipfile.ZIP_STORED if f.suffix in (".safetensors", ".gguf", ".bin") else zipfile.ZIP_DEFLATED
                zf.write(f, f"{top}/{f.relative_to(src).as_posix()}", compress_type=ct)
        info["zips"].append(z.name)
        print(f"{z.name}: 파일 {len(group)}개, {z.stat().st_size / 2**30:.2f}GB")
    for j, f in enumerate(big, 1):
        names = []
        size, k = f.stat().st_size, 0
        with open(f, "rb") as fp:
            while fp.tell() < size:          # 조각마다 8MB 씩 복사(1.9GB 를 한 번에 메모리에 올리지 않음)
                k += 1
                name = f"{top}_big{j}_{f.name}.part{k:03d}"
                with open(out / name, "wb") as op:
                    left = PART_LIMIT
                    while left and (b := fp.read(min(8 << 20, left))):
                        op.write(b); left -= len(b)
                names.append(name)
        info["big_files"].append({"path": f.relative_to(src).as_posix(), "size": f.stat().st_size,
                                  "sha256": sha256(f), "parts": names})
        print(f"큰 파일 {f.name}: 조각 {len(names)}개")
    print("릴리스 압축 완료:", out)
    return info


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what in ("portable", "all"):
        build_portable()
    if what in ("setup", "all"):
        build_setup()
    if what == "release":
        build_release()
    if what == "code":
        build_code()
    if what == "pack":
        pack_parts(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4] if len(sys.argv) > 4 else "")
