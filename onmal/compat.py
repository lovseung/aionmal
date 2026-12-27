"""경로 호환 보정. 프로그램 폴더 경로에 '▶'·한글이 있으면 일부 네이티브 라이브러리가 파일을 못 연다(2026-12-14 실측).
- nagisa(일본어 형태소, Qwen3-ForcedAligner 가 import 함): DyNet 이 nagisa_v001.model 을 못 읽어 import 자체가 실패.
  → 모델 파일만 ASCII 경로로 복사하고, nagisa 패키지 __init__(기본 Tagger 생성)을 건너뛰어 직접 만든다."""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import types
from pathlib import Path

from .version import DIST_ID


def ascii_dir(name: str) -> Path | None:
    """쓰기 가능한 ASCII 전용 폴더. 사용자 이름이 한글이어도 되도록 후보를 차례로 시험."""
    cands = [Path(tempfile.gettempdir()), Path(os.environ.get("PUBLIC", r"C:\Users\Public")), Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData"))]
    for c in cands:
        d = c / DIST_ID / name
        if str(d).isascii():
            try:
                d.mkdir(parents=True, exist_ok=True)
                return d
            except OSError:
                continue
    return None


def fix_nagisa() -> None:
    if "nagisa" in sys.modules:
        return
    import importlib.util
    spec = importlib.util.find_spec("nagisa")
    if spec is None or not spec.submodule_search_locations:
        return
    pkg_dir = Path(list(spec.submodule_search_locations)[0])
    if str(pkg_dir).isascii():
        return                                                   # 정상 경로면 원래 방식 그대로
    dst = ascii_dir("nagisa")
    if dst is None:
        return                                                   # 대안 없음: 일본어 정렬만 실패하고 비례 시각으로 계속됨
    src = pkg_dir / "data" / "nagisa_v001.model"
    model = dst / src.name
    if not model.exists() or model.stat().st_size != src.stat().st_size:
        shutil.copyfile(src, model)
    # 패키지 __init__ 을 실행하지 않는 빈 패키지로 등록 → 하위 모듈(tagger)만 불러온다
    pkg = types.ModuleType("nagisa")
    pkg.__path__ = [str(pkg_dir)]
    sys.modules["nagisa"] = pkg
    from nagisa.tagger import Tagger
    t = Tagger(params=str(model))
    for k in ("wakati", "tagging", "filter", "extract", "postagging", "decode"):
        setattr(pkg, k, getattr(t, k))
    pkg.tagger = t
    pkg.version = pkg.__version__ = "0.2.11"
