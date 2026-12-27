"""통합 폴더 기준 경로(LipSync AI 의 paths.py 방식). 폴더 전체를 옮겨도 동작하도록 이 파일 위치에서 계산한다.
캐시·모델은 작업 폴더 안에 둔다(사용자 결정 2026-12-14). 전역 환경변수는 건드리지 않고 이 프로세스에만 설정한다."""
from __future__ import annotations

import os
import tempfile
from contextlib import contextmanager
from pathlib import Path

from .version import DIST_ID

ROOT = Path(__file__).resolve().parent.parent
BIN = ROOT / "bin"
MODELS = ROOT / "models"


def _writable(d: Path) -> bool:
    try:
        d.mkdir(parents=True, exist_ok=True)
        t = d / ".write_test"
        t.write_text("x")
        t.unlink()
        return True
    except OSError:
        return False


# 폴더가 쓰기 가능(Portable, 사용자 폴더 설치)이면 폴더 안에, 아니면(Program Files 설치) 사용자 데이터 폴더에 저장
def _user_data() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA", str(Path.home())))
    new, old = base / DIST_ID, base / "StacyOnmalAI"          # old: 1.3.2 까지의 이름
    if old.exists() and not new.exists():
        try:
            old.rename(new)
        except OSError:
            return old
    return new


DATA = ROOT if _writable(ROOT / "logs") else _user_data()
CONFIG = DATA / "config"
LOGS = DATA / "logs"
CACHE = DATA / "cache"
DEFAULT_OUT = DATA / "output"
# Program Files 설치본은 모델 폴더에 못 쓴다 → 새로 받는 모델은 사용자 데이터 쪽에
MODELS_W = MODELS if _writable(MODELS) else DATA / "models"

for _d in (LOGS, CONFIG, CACHE, MODELS_W):
    _d.mkdir(parents=True, exist_ok=True)

os.environ.setdefault("HF_HOME", str(CACHE / "huggingface"))
os.environ.setdefault("TORCH_HOME", str(CACHE / "torch"))
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

# 외부 PATH의 ffmpeg 대신 통합 폴더의 bin을 우선 사용(하위 프로세스도 상속)
if BIN.is_dir():
    os.environ["PATH"] = str(BIN) + os.pathsep + os.environ.get("PATH", "")


# faster-whisper(CTranslate2)가 찾는 cublas64_12.dll·cudnn 을 torch 가 가진 것으로 함께 쓴다(별도 설치 없이).
# Windows 는 DLL 을 못 찾으면 예외 없이 죽을 수 있어 import 전에 PATH 앞에 넣는다(add_dll_directory 만으로는 부족 사례 보고).
def _torch_lib() -> None:
    import importlib.util
    spec = importlib.util.find_spec("torch")
    if spec and spec.submodule_search_locations:
        lib = Path(list(spec.submodule_search_locations)[0]) / "lib"
        if lib.is_dir():
            os.environ["PATH"] = str(lib) + os.pathsep + os.environ.get("PATH", "")
            if hasattr(os, "add_dll_directory"):
                os.add_dll_directory(str(lib))


_torch_lib()


def exe(name: str) -> str:
    p = BIN / f"{name}.exe"
    return str(p) if p.exists() else name


def model_dir(name: str) -> Path:
    """모델 폴더: 프로그램 안에서 업데이트한 모델(쓰기 가능한 쪽, manifest 있음)을 먼저, 다음은 배포에 포함된 models/."""
    w = MODELS_W / name
    if MODELS_W != MODELS and (w / "manifest.json").exists():
        return w
    p = MODELS / name
    return p if p.exists() else w


@contextmanager
def ascii_copy(path: str):
    """한글/특수문자 경로를 못 읽는 네이티브 라이브러리용: ASCII 임시 경로에 하드링크/복사해서 넘긴다."""
    import shutil
    ext = os.path.splitext(path)[1]
    with tempfile.TemporaryDirectory(prefix="onmal_") as td:
        dst = os.path.join(td, "in" + ext)
        try:
            os.link(path, dst)
        except OSError:
            shutil.copyfile(path, dst)
        yield dst
