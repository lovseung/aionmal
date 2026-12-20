"""번역 모델 맞춤 학습(LoRA) 관리: 바탕 모델·학습 환경 위치, 학습 결과 목록, GGUF 변환. Qt 없이(시험·작업 프로세스에서도 씀).
원본 모델(GGUF·학습용 원본)은 읽기만 하고, 결과는 models/lora/<번역 모델 키>/<이름>/ 에 어댑터로만 저장한다."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from . import paths

TRAIN = paths.ROOT / "tools" / "train"
TRAIN_PY = TRAIN / "python" / "python.exe"        # 프로그램 runtime 과 같은 내장형 파이썬 3.12(시스템 파이썬 불필요, 폴더째 옮겨도 동작)
CONVERT = TRAIN / "llama.cpp-b13171" / "convert_lora_to_gguf.py"      # bin/llama 의 llama-server 와 같은 빌드(b13171)
NOWIN = 0x08000000

# 학습할 수 있는 번역 모델: GGUF(번역에 씀) 키 → 학습용 원본(비양자화) 모델. 실측 전 모델은 note 로 알림.
BASES = {
    "hy-mt3-7b": {"repo": "tencent/Hy-MT3-7B", "dir": "Hy-MT3-7B", "size": "15GB", "license": "Apache 2.0",
                  "need_gb": 8, "note": "권장 · 실측: 그래픽 메모리 최대 7GB, 100줄×3회 약 3분"},
    "gemma4-12b": {"repo": "huihui-ai/Huihui-gemma-4-12B-it-qat-q4_0-unquantized-abliterated", "dir": "gemma-4-12b-abliterated",
                   "size": "24GB", "license": "Apache 2.0", "need_gb": 12,
                   "note": "가능 · 실측: 그래픽 메모리 최대 10GB(다른 프로그램을 닫으세요), 불러오기 4~5분, 100줄×3회 약 14분"},
}


def base_dir(key: str) -> Path:
    return paths.MODELS_W / "train_base" / BASES[key]["dir"]


def base_ready(key: str) -> bool:
    d = base_dir(key)
    idx = d / "model.safetensors.index.json"
    if idx.exists():                                         # 여러 조각이면 조각이 모두 있어야
        try:
            return all((d / f).exists() for f in set(json.loads(idx.read_text(encoding="utf-8"))["weight_map"].values()))
        except (OSError, ValueError, KeyError):
            return False
    return (d / "model.safetensors").exists() and (d / "config.json").exists()


def env_ready() -> bool:
    return TRAIN_PY.exists() and CONVERT.exists()


def root(key: str) -> Path:
    return paths.MODELS_W / "lora" / key


def adapters(key: str) -> list[dict]:
    """학습 결과 목록(최근 것 먼저). gguf = 번역에 붙이는 파일(변환 끝난 것만 쓸 수 있음)."""
    out = []
    d = root(key)
    if not d.exists():
        return out
    for x in d.iterdir():
        if not (x / "adapter" / "adapter_config.json").exists():
            continue
        try:
            meta = json.loads((x / "meta.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            meta = {}
        g = x / "adapter.gguf"
        out.append({"name": x.name, "dir": x, "gguf": g if g.exists() else None, "meta": meta})
    return sorted(out, key=lambda a: a["meta"].get("created", ""), reverse=True)


def unfinished(key: str) -> list[Path]:
    """멈춘 학습(체크포인트만 있고 결과 없음) — 이어서 할 수 있음."""
    d = root(key)
    return [x for x in d.iterdir() if (x / "checkpoint" / "state.json").exists() and not (x / "adapter").exists()] if d.exists() else []


def convert(key: str, name: str) -> Path:
    """학습 결과(PEFT) → llama-server 가 읽는 LoRA GGUF. 실패하면 RuntimeError(마지막 줄 포함)."""
    d = root(key) / name
    out = d / "adapter.gguf"
    r = subprocess.run([str(TRAIN_PY), str(CONVERT), "--base", str(base_dir(key)), "--outtype", "f16", "--outfile", str(out),
                        str(d / "adapter")], capture_output=True, creationflags=NOWIN,
                       env={**_env(), "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"})
    if r.returncode != 0 or not out.exists():
        tail = r.stderr.decode("utf-8", "ignore").strip().splitlines()[-4:]
        raise RuntimeError("학습 결과를 번역용 파일(GGUF)로 바꾸지 못했습니다: " + " / ".join(tail))
    return out


def _env() -> dict:
    import os
    e = {k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH")}
    e.update(HF_HUB_OFFLINE="1", USE_HUB_KERNELS="NO")
    return e


def set_active(settings, key: str, gguf) -> None:
    """설정에는 결과 이름만 저장(절대 경로를 쓰면 프로그램 폴더를 옮겼을 때 결과가 빠짐)."""
    settings.setValue(f"lora/{key}", Path(gguf).parent.name if gguf else "")


def active(settings, key: str) -> Path | None:
    """지금 번역에 붙이는 학습 결과(GGUF). 설정이 없거나 파일이 사라졌으면 None(원본 모델 그대로).
    예전 판이 저장한 절대 경로가 없어졌으면(폴더를 옮김) 같은 이름의 결과를 이 프로그램 폴더에서 찾는다."""
    v = settings.value(f"lora/{key}", "") if settings is not None else ""
    if not v:
        return None
    p = Path(v)
    if not p.is_absolute():
        p = root(key) / v / "adapter.gguf"
    elif not p.exists():
        p = root(key) / p.parent.name / "adapter.gguf"
    return p if p.exists() else None
