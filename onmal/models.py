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
                  "license": "Apache 2.0", "note": "기본 번역 모델. 번역 후보 3종 비교에서 선정(거부 0건). GPU 에 전부 올라가 빠름"},
    "hy-mt3-30b": {"kind": "mt", "name": "Hy-MT3-30B-A3B (Q4_K_M, 고급 품질)", "short": "Hy-MT3-30B", "role": "번역(고급 품질, 느림)",
                   "repo": "tencent/Hy-MT3-30B-A3B-GGUF", "dir": "Hy-MT3-30B-A3B-GGUF", "check": "Hy-MT3-30B-A3B-Q4_K_M.gguf",
                   "files": ["Hy-MT3-30B-A3B-Q4_K_M.gguf", "LICENSE.txt", "README.md"], "size": "18.2GB",
                   "license": "Apache 2.0", "fit": True,
                   # 카드 권장값은 temperature 0.7 / top_p 1.0. 자막이 실행마다 크게 달라지지 않게 온도만 낮춘다
                   "gen": {"temperature": 0.3, "top_p": 1.0, "top_k": -1, "repeat_penalty": 1.0},
                   "note": "고급 품질용 선택 모델(MoE, 실제 계산 3B). 12GB 그래픽카드에 다 들어가지 않아 일부를 CPU 로 돌림 → 7B 보다 느림"},
    "gemma4-26b": {"kind": "mt", "engine": "llm", "name": "Gemma 4 26B-A4B 검열 해제 (큰 모델 · 느림)", "short": "Gemma4-26B",
                   "role": "번역(범용 대형 모델, 고급)", "repo": "huihui-ai/Huihui-gemma-4-26B-A4B-it-qat-q4_0-unquantized-abliterated-GGUF",
                   "dir": "gemma-4-26b-a4b-abliterated",
                   "check": "Huihui-gemma-4-26B-A4B-it-qat-q4_0-unquantized-abliterated-Q4_K.gguf",
                   "files": ["Huihui-gemma-4-26B-A4B-it-qat-q4_0-unquantized-abliterated-Q4_K.gguf", "README.md"],
                   "size": "15.6GB", "license": "Apache 2.0", "fit": True,
                   "gen": {"temperature": 0.3, "top_p": 0.95, "top_k": 64, "repeat_penalty": 1.0},
                   "note": "Google Gemma 4 의 거부 제거(abliterated)판. 한·일·중 문맥과 말투가 자연스러움. MoE(실제 계산 4B), 일부 CPU 사용"},
    "gemma4-12b": {"kind": "mt", "engine": "llm", "name": "Gemma 4 12B 검열 해제 (추천 · 빠름)", "short": "Gemma4-12B",
                   "role": "번역(범용 모델, 빠름)", "repo": "huihui-ai/Huihui-gemma-4-12B-it-qat-q4_0-unquantized-abliterated-GGUF",
                   "dir": "gemma-4-12b-abliterated",
                   "check": "Huihui-gemma-4-12B-it-qat-q4_0-unquantized-abliterated-Q4_K.gguf",
                   "files": ["Huihui-gemma-4-12B-it-qat-q4_0-unquantized-abliterated-Q4_K.gguf", "README.md"],
                   "size": "6.9GB", "license": "Apache 2.0",
                   "gen": {"temperature": 0.3, "top_p": 0.95, "top_k": 64, "repeat_penalty": 1.0},
                   "note": "Gemma 4 12B 거부 제거판. 그래픽카드에 전부 올라가 빠름"},
    "cohere-asr": {"kind": "asr", "engine": "cohere", "name": "Cohere Transcribe 2.0", "short": "Cohere 2.0",
                   "role": "음성 인식(14개 언어, 들은 그대로)", "repo": "CohereLabs/cohere-transcribe-2.0",
                   "dir": "cohere-transcribe-2.0", "check": "model.safetensors", "size": "4.1GB", "license": "Apache 2.0",
                   "note": "한·일·중·영·불 등 14개 언어. 단어 시각을 스스로 냄(정렬기 불필요). 별도 transformers 5.27 사용"},
    # 2026-12-16 사용자 요청으로 받아 비교 시험하는 검열 해제 후보 3개(모두 Apache 2.0, 무료). 기본 배포 묶음에는 넣지 않는다.
    "qwen4-35b": {"kind": "mt", "engine": "llm", "name": "Qwen4-35B-A3B 검열 해제 (시험)", "short": "Qwen4-35B",
                  "role": "번역(범용 대형 모델, 최신)", "repo": "AtomicChat/Qwen4-35B-A3B-Uncensored-GGUF",
                  "dir": "qwen4-35b-a3b-uncensored", "check": "Qwen4-35B-A3B-Uncensored-AD-IQ4_XS-00001-of-00002.gguf",
                  "files": ["Qwen4-35B-A3B-Uncensored-AD-IQ4_XS-00001-of-00002.gguf",
                            "Qwen4-35B-A3B-Uncensored-AD-IQ4_XS-00002-of-00002.gguf", "LICENSE", "README.md"],
                  "size": "35.4GB", "license": "Apache 2.0", "fit": True,
                  "gen": {"temperature": 0.3, "top_p": 0.8, "top_k": 20, "repeat_penalty": 1.0},
                  "note": "Qwen4 MoE(실제 계산 3B) 검열 해제판. 제작자 측정 거부 0/50. 메모리를 많이 써서 다른 프로그램을 닫고 쓰는 것을 권함"},
    # 2026-12-20 수정 요청서 9번: 음성 인식 모델 추가(크기·라이선스는 Hugging Face 실제 파일 기준, 2026-12-20 조회)
    "whisper-large-v3": {"kind": "asr", "engine": "whisper", "name": "faster-whisper large-v3", "short": "Whisper large-v3",
                         "role": "음성 인식(99개 언어, 정확도 우선)", "repo": "Systran/faster-whisper-large-v3",
                         "dir": "faster-whisper-large-v3", "check": "model.bin", "size": "2.9GB", "license": "MIT",
                         "note": "OpenAI Whisper large-v3 의 CTranslate2 변환판. turbo 보다 느리지만 디코더가 커서 정확도가 높은 편"},
    "whisperx": {"kind": "asr", "engine": "whisperx", "name": "WhisperX 방식 (large-v3 + 단어 시각 정렬)", "short": "WhisperX 방식",
                 "role": "음성 인식 + wav2vec2 단어 시각 정렬", "repo": "Systran/faster-whisper-large-v3",
                 "dir": "faster-whisper-large-v3", "check": "model.bin", "uses": ["whisper-large-v3", "w2v-en", "w2v-ja"],
                 "size": "2.9GB + 정렬 1.6GB", "license": "MIT / Apache 2.0",
                 "note": "WhisperX 와 같은 순서(faster-whisper 인식 → 같은 wav2vec2 정렬 모델로 글자 시각)를 이 프로그램 안에 구현. "
                         "whisperx 패키지는 torch 2.8 고정이라 설치하지 않음(사용자 결정 2026-12-20). 정렬은 영어·일본어만"},
    "kotoba-whisper": {"kind": "asr", "engine": "kotoba", "name": "Kotoba-Whisper v2.1 (일본어 전용)", "short": "Kotoba v2.1",
                       "role": "일본어 음성 인식(문장부호 자동)", "repo": "kotoba-tech/kotoba-whisper-v2.1",
                       "dir": "kotoba-whisper-v2.1", "check": "model.safetensors",
                       "files": ["*.json", "merges.txt", "model.safetensors", "README.md"], "uses": ["punct-47"],
                       "size": "2.9GB", "license": "Apache 2.0",
                       "note": "일본어 ReazonSpeech 로 증류한 Whisper(0.8B). 문장부호는 punctuators 모델로 붙임(모델 카드 방식). 시각은 Qwen3 정렬기"},
    "reazon-k2": {"kind": "asr", "engine": "reazon", "name": "ReazonSpeech k2 v2 (일본어 전용)", "short": "ReazonSpeech k2",
                  "role": "일본어 음성 인식(가볍고 CPU)", "repo": "reazon-research/reazonspeech-k2-v2",
                  "dir": "reazonspeech-k2-v2", "check": "tokens.txt",
                  "files": ["encoder-epoch-99-avg-1.onnx", "decoder-epoch-99-avg-1.onnx", "joiner-epoch-99-avg-1.onnx",
                            "tokens.txt", "README.md"], "uses": ["punct-47"], "size": "0.6GB", "license": "Apache 2.0",
                  "note": "Zipformer RNN-T(1.6억 매개변수), sherpa-onnx 로 CPU 에서 실행. 구간당 약 30초까지(말소리 구간으로 나눠 넣음)"},
    "w2v-en": {"kind": "align", "name": "wav2vec2-base-960h (영어 정렬)", "short": "정렬 영어", "role": "WhisperX 방식 영어 글자 시각",
               "repo": "facebook/wav2vec2-base-960h", "dir": "wav2vec2-base-960h", "check": "model.safetensors",
               "files": ["*.json", "model.safetensors", "README.md"], "size": "0.36GB", "license": "Apache 2.0",
               "note": "WhisperX 기본 영어 정렬 모델과 같음"},
    "w2v-ja": {"kind": "align", "name": "wav2vec2-large-xlsr-53-japanese (일본어 정렬)", "short": "정렬 일본어",
               "role": "WhisperX 방식 일본어 글자 시각", "repo": "jonatasgrosman/wav2vec2-large-xlsr-53-japanese",
               "dir": "wav2vec2-large-xlsr-53-japanese", "check": "pytorch_model.bin",
               "files": ["*.json", "pytorch_model.bin", "README.md"], "size": "1.2GB", "license": "Apache 2.0",
               "note": "WhisperX 기본 일본어 정렬 모델과 같음"},
    "punct-47": {"kind": "punct", "name": "punct_cap_seg 47개 언어 (문장부호)", "short": "문장부호",
                 "role": "문장부호가 없는 인식 결과에 。、？ 붙이기", "repo": "1-800-BAD-CODE/punct_cap_seg_47_language",
                 "dir": "punct-cap-seg-47lang", "check": "punct_cap_seg_47lang.onnx",
                 "files": ["config.yaml", "punct_cap_seg_47lang.onnx", "spe_unigram_64k_lowercase_47lang.model", "README.md"],
                 "size": "0.22GB", "license": "Apache 2.0", "note": "Kotoba-Whisper v2.1 모델 카드가 쓰는 것과 같은 모델(pcs_47lang)"},
    "diar": {"kind": "diar", "name": "pyannote speaker-diarization-community-1", "short": "화자 분리",
             "role": "화자 구분(대화 ‘- ’ 자막)", "repo": "pyannote-community/speaker-diarization-community-1",
             "dir": "speaker-diarization-community-1", "check": "config.yaml",
             "files": ["*.yaml", "embedding/*", "plda/*", "segmentation/*", "README.md"], "size": "32MB",
             "license": "CC-BY-4.0 (출처: pyannote, 상업 이용 가능)",
             "note": "누가 말하는지 나눔. 2026-12-15 비교 시험(남녀 섞인 대화 261쌍)에서 정확도 89.7%, 하이픈 잘못 붙임 0건"},
}

DEFAULTS = ["qwen-asr", "qwen-aligner", "gemma4-12b", "diar"]          # 첫 실행 때 받기를 권하는 모델
# 배포 파일에 넣는 모델(설치 직후 인터넷 없이 동작). 큰 번역 모델은 '모델' 창에서 받는다(전부 넣으면 약 100GB).
# 빌드할 때 환경변수 ONMAL_BUNDLE=all 이면 배포 가능한(no_bundle 아님) 모델을 모두 넣는다.
BUNDLE = ["qwen-asr", "qwen-aligner", "whisper-turbo", "hy-mt3-7b", "gemma4-12b", "cohere-asr", "diar"]
# 처음 고르는 번역 모델: 48문장 비교에서 7B 보다 정확·자연스러움(사용자 결정 2026-12-15)
DEFAULT_MT = "gemma4-12b"


def bundle_keys() -> list[str]:
    if os.environ.get("ONMAL_BUNDLE") == "all":
        # 개인용 전부 포함 판(작업 폴더 전용, GitHub 에 올리지 않음 — build.py 가 release 를 막음): 배포 제외 모델(Gemma 3)까지 넣는다
        return list(CATALOG)
    return list(BUNDLE)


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
    for k in m.get("uses", []):                          # 함께 쓰는 모델(정렬·문장부호) 먼저. 같은 폴더를 쓰는 항목은 그쪽 받기로 대신
        if k != key and not installed(k):
            download(k)
    if any(k != key and CATALOG[k]["dir"] == m["dir"] for k in m.get("uses", [])):
        return paths.model_dir(m["dir"])
    old = os.environ.get("HF_HUB_OFFLINE")
    os.environ["HF_HUB_OFFLINE"] = "0"
    try:
        import huggingface_hub.constants as c
        c.HF_HUB_OFFLINE = False                     # 이미 import 된 경우 상수에 반영
        from huggingface_hub import snapshot_download
        dst = paths.MODELS_W / m["dir"]
        snapshot_download(m["repo"], local_dir=str(dst), allow_patterns=m.get("files"))
        from .update import make_manifest                 # 원본 해시와 대조하고 무결성 기준(manifest.json)을 남긴다
        make_manifest(key, dst, source="download")
        return dst
    finally:
        if old is None:
            os.environ.pop("HF_HUB_OFFLINE", None)
        else:
            os.environ["HF_HUB_OFFLINE"] = old
