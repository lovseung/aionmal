"""배포 빌드: python installer/build.py [portable|setup|release|all]
1) StacyOnmalAI.exe 컴파일(버전 정보 포함)  2) dist/Portable/StacyOnmalAI_v<버전>_Portable  3) dist/Setup 설치 프로그램
4) release: GitHub 릴리스용 압축(dist/Release/v<버전>). 릴리스 파일 한 개 2GB 제한 → Portable을 각각 따로 풀리는 zip 여러 개로 나눔.
버전은 onmal/version.py 에서만 읽는다. 이미 같은 버전 폴더가 있으면 덮어쓰지 않고 중단한다.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from onmal.version import APP_ID, APP_NAME, VERSION  # noqa: E402

CSC = r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
ISCC = r"C:\Program Files\Inno Setup 7\ISCC.exe"
PORTABLE = ROOT / "dist" / "Portable" / f"{APP_ID}_v{VERSION}_Portable"
# 배포에 넣는 항목(개발용 파일 제외). AI 모델(약 12.6GB)은 넣지 않는다: 첫 실행 때 프로그램이 받아 models/ 에 저장
# (CLAUDE.md 3항·전문가2 권고, 디스크·GitHub 2GB 제한). runtime/bin 은 통째로 복사.
INCLUDE_DIRS = ["onmal", "runtime", "bin"]
INCLUDE_FILES = ["README.md", "CHANGELOG.md"]


def build_exe(dest: Path) -> Path:
    """csc.exe 는 ANSI 프로그램이라 '▶' 같은 문자가 든 경로를 못 읽는다 → ASCII 임시 폴더에서 컴파일."""
    v4 = VERSION + ".0.0"
    with tempfile.TemporaryDirectory(prefix="onmal_build_") as td:
        shutil.copy(ROOT / "launcher" / "launcher.cs", Path(td) / "launcher.cs")
        shutil.copy(ROOT / "onmal" / "assets" / "app.ico", Path(td) / "app.ico")
        (Path(td) / "info.cs").write_text(
            "using System.Reflection;\n"
            f'[assembly: AssemblyTitle("{APP_NAME}")]\n[assembly: AssemblyProduct("{APP_NAME}")]\n'
            f'[assembly: AssemblyVersion("{v4}")]\n[assembly: AssemblyFileVersion("{v4}")]\n', encoding="utf-8")
        out = Path(td) / f"{APP_ID}.exe"
        subprocess.run([CSC, "-nologo", "-target:winexe", "-codepage:65001", "-reference:System.Windows.Forms.dll",
                        f"-win32icon:{Path(td) / 'app.ico'}", f"-out:{out}", str(Path(td) / "launcher.cs"), str(Path(td) / "info.cs")], check=True)
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copy(out, dest / out.name)
        return dest / out.name


def build_portable() -> None:
    if PORTABLE.exists():
        sys.exit(f"이미 있음(덮어쓰지 않음): {PORTABLE}\n버전을 올리거나 기존 폴더를 날짜·시각을 붙여 보관한 뒤 다시 실행하세요.")
    PORTABLE.mkdir(parents=True)
    for d in INCLUDE_DIRS:       # robocopy: 종료 코드 8 미만이 성공
        r = subprocess.run(["robocopy", str(ROOT / d), str(PORTABLE / d), "/E", "/XD", "__pycache__",
                            "/NFL", "/NDL", "/NJH", "/NJS", "/NP"], capture_output=True)
        if r.returncode >= 8:
            sys.exit(f"복사 실패: {d}")
    for f in INCLUDE_FILES:
        shutil.copy(ROOT / f, PORTABLE / f)
    for d in ("logs", "output", "config", "cache", "models"):
        (PORTABLE / d).mkdir(exist_ok=True)
    build_exe(PORTABLE)
    print("Portable 완료:", PORTABLE)


def build_setup() -> None:
    if not PORTABLE.exists():
        sys.exit("먼저 portable 을 빌드하세요.")
    (ROOT / "dist" / "Setup").mkdir(parents=True, exist_ok=True)
    subprocess.run([ISCC, "/Q", f"/DAppVer={VERSION}", f"/DSrcDir={PORTABLE}", f"/DIconFile={ROOT / 'onmal' / 'assets' / 'app.ico'}",
                    str(ROOT / "installer" / f"{APP_ID}.iss")], check=True, cwd=ROOT / "installer")
    print("Setup 완료:", ROOT / "dist" / "Setup")


RUNTIME_DATA = {"models", "cache", "logs", "config", "output"}
PART_LIMIT = 1_900_000_000      # zip 한 개에 넣을 원본 크기 상한(압축 후는 이보다 작다 → 2GB 제한 안전)


def build_release() -> None:
    """Portable을 '같은 폴더에 모두 풀면 완성되는' 독립 zip 여러 개로 만든다(분할 압축과 달리 각 zip이 단독으로 열린다)."""
    if not PORTABLE.exists():
        sys.exit("먼저 portable 을 빌드하세요.")
    pack_parts(PORTABLE, ROOT / "dist" / "Release" / f"v{VERSION}")
    for f in (ROOT / "dist" / "Setup").glob(f"{APP_ID}_Setup_v{VERSION}*"):
        print("Setup 그대로 사용:", f.name, f"{f.stat().st_size / 2**30:.2f}GB")


def pack_parts(src: Path, out: Path, top: str = "") -> None:
    """src 폴더를 독립 zip 여러 개로(각 2GB 미만). 이전 버전 보관본에도 쓴다: python installer/build.py pack <폴더> <출력폴더> [압축 안 최상위 이름]"""
    import zipfile
    if out.exists():
        sys.exit(f"이미 있음(덮어쓰지 않음): {out}")
    out.mkdir(parents=True)
    # 실행 시험 중 생긴 모델·캐시·로그·설정은 배포에 넣지 않는다(빈 폴더 자리는 프로그램이 만든다)
    files = sorted(p for p in src.rglob("*") if p.is_file() and p.relative_to(src).parts[0] not in RUNTIME_DATA)
    parts, cur, size = [], [], 0
    for f in files:
        n = f.stat().st_size
        if cur and size + n > PART_LIMIT:
            parts.append(cur); cur, size = [], 0
        cur.append(f); size += n
    parts.append(cur)
    top = top or src.name
    for i, group in enumerate(parts, 1):
        z = out / f"{top}_part{i}of{len(parts)}.zip"
        with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as zf:
            for f in group:
                zf.write(f, f"{top}/{f.relative_to(src).as_posix()}")
        print(f"{z.name}: 파일 {len(group)}개, {z.stat().st_size / 2**30:.2f}GB")
    print("릴리스 압축 완료:", out)


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what in ("portable", "all"):
        build_portable()
    if what in ("setup", "all"):
        build_setup()
    if what == "release":
        build_release()
    if what == "pack":
        pack_parts(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4] if len(sys.argv) > 4 else "")
