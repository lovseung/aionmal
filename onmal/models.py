"""모델 목록·설치 확인·내려받기. 크기·라이선스는 2026-12-14 Hugging Face 실제 파일 기준."""
from __future__ import annotations

import os
from pathlib import Path

from . import paths

CATALOG: dict[str, dict] = {
    "qwen-asr": {"kind": "asr", "engine": "qwen", "name": "Qwen3-ASR-1.7B", "short": "Qwen3-ASR", "role": "음성 인식(52개 언어, 언어 감지)",
                 "repo": "Qwen/Qwen3-ASR-1.7B", "dir": "Qwen3-ASR-1.7B", "check": "model.safetensors.index.json",
                 "size": "4.4GB", "license": "Apache 2.0", "note": "기본 인식 엔진. 한·일·중·영 시험 결과는 작업기록 참고"},
    "qwen-aligner": {"kind": "align", "name": "Qwen3-ForcedAligner-0.6B", "short": "Aligner", "role": "단어·글자 시각 정렬",
                     "repo": "Qwen/Qwen3-ForcedAligner-0.6B", "dir": "Qwen3-ForcedAligner-0.6B", "check": "model.safetensors",
                     "size": "1.7GB", "license": "Apache 2.0", "note": "자막 시작·끝 시각을 정밀하게 맞춤"},
    "whisper-turbo": {"kind": "asr", "engine": "whisper", "name": "faster-whisper large-v3-turbo", "short": "Whisper turbo",
                      "role": "음성 인식(가벼운 대체)", "repo": "deepdml/faster-whisper-large-v3-turbo-ct2",
                      "dir": "faster-whisper-large-v3-turbo", "check": "model.bin", "size": "1.5GB", "license": "MIT",
                      "note": "빠르고 VRAM 이 적음. 욕설 별표 사례가 보고되어 별표가 나오면 ⚠ 표시"},
    "hy-mt3-7b": {"kind": "mt", "name": "Hy-MT3-7B (Q4_K_M)", "short": "Hy-MT3-7B", "role": "번역(102개 언어)",
                  "repo": "tencent/Hy-MT3-7B-GGUF", "dir": "Hy-MT3-7B-GGUF", "check": "Hy-MT3-7B-Q4_K_M.gguf",
                  "files": ["Hy-MT3-7B-Q4_K_M.gguf", "LICENSE.txt", "README.md"], "size": "4.8GB",
                  "license": "Apache 2.0", "note": "번역 후보 3종 비교에서 선정(거부 0건). 원문에 없는 욕을 덧붙이는 경우가 있어 확인 필요"},
}

DEFAULTS = ["qwen-asr", "qwen-aligner", "hy-mt3-7b"]          # 첫 실행 때 받기를 권하는 모델


def path(key: str) -> Path:
    m = CATALOG[key]
    d = paths.model_dir(m["dir"])
    return d / m["check"] if m["kind"] == "mt" else d


def installed(key: str) -> bool:
    m = CATALOG.get(key)
    return bool(m) and (paths.model_dir(m["dir"]) / m["check"]).exists()


def download(key: str) -> Path:
    """Hugging Face 에서 받는다. 사용자 환경변수 HF_HUB_OFFLINE=1 이 있어도 이 호출에서만 끈다."""
    m = CATALOG[key]
    old = os.environ.get("HF_HUB_OFFLINE")
    os.environ["HF_HUB_OFFLINE"] = "0"
    try:
        import huggingface_hub.constants as c
        c.HF_HUB_OFFLINE = False                     # 이미 import 된 경우 상수에 반영
        from huggingface_hub import snapshot_download
        dst = paths.MODELS_W / m["dir"]
        snapshot_download(m["repo"], local_dir=str(dst), allow_patterns=m.get("files"))
        return dst
    finally:
        if old is None:
            os.environ.pop("HF_HUB_OFFLINE", None)
        else:
            os.environ["HF_HUB_OFFLINE"] = old
