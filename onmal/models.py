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
    "gemma4-26b": {"kind": "mt", "engine": "llm", "name": "Gemma 4 26B-A4B 검열 해제 (추천 · 최고 품질)", "short": "Gemma4-26B",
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
    "gpt-oss-20b": {"kind": "mt", "engine": "llm", "name": "gpt-oss-20b 검열 해제 (OpenAI 오픈소스)", "short": "gpt-oss-20B",
                    "role": "번역(ChatGPT 오픈소스 모델)", "repo": "bartowski/huihui-ai_Huihui-gpt-oss-20b-BF16-abliterated-GGUF",
                    "dir": "gpt-oss-20b-abliterated", "check": "huihui-ai_Huihui-gpt-oss-20b-BF16-abliterated-MXFP4_MOE.gguf",
                    "files": ["huihui-ai_Huihui-gpt-oss-20b-BF16-abliterated-MXFP4_MOE.gguf"], "size": "11.3GB",
                    "license": "Apache 2.0", "fit": True,
                    "gen": {"temperature": 0.3, "top_p": 1.0, "top_k": 0, "repeat_penalty": 1.0,
                            "chat_template_kwargs": {"reasoning_effort": "low"}},
                    "note": "OpenAI gpt-oss-20b 의 거부 제거판(MoE, 실제 계산 3.6B). 원본은 성적 표현을 거부해 검열 해제판을 씀"},
    "qwen3-30b": {"kind": "mt", "engine": "llm", "name": "Qwen3-30B-A3B-Instruct-2507 검열 해제", "short": "Qwen3-30B",
                  "role": "번역(범용 대형 모델)", "repo": "mradermacher/Huihui-Qwen3-30B-A3B-Instruct-2507-abliterated-GGUF",
                  "dir": "qwen3-30b-a3b-abliterated", "check": "Huihui-Qwen3-30B-A3B-Instruct-2507-abliterated.Q4_K_M.gguf",
                  "files": ["Huihui-Qwen3-30B-A3B-Instruct-2507-abliterated.Q4_K_M.gguf"], "size": "17.3GB",
                  "license": "Apache 2.0", "fit": True,
                  "gen": {"temperature": 0.3, "top_p": 0.8, "top_k": 20, "repeat_penalty": 1.0},
                  "note": "Alibaba Qwen3 의 거부 제거판(MoE, 실제 계산 3B). 중국어 원문에 강함. 일부 CPU 사용"},
    "gemma3-12b": {"kind": "mt", "engine": "llm", "name": "Gemma 3 12B 검열 해제", "short": "Gemma3-12B",
                   "role": "번역(범용 모델)", "repo": "mlabonne/gemma-3-12b-it-abliterated-GGUF",
                   "dir": "gemma-3-12b-abliterated", "check": "gemma-3-12b-it-abliterated.q4_k_m.gguf",
                   "files": ["gemma-3-12b-it-abliterated.q4_k_m.gguf"], "size": "6.8GB",
                   "license": "Gemma 이용약관", "no_bundle": True,
                   "gen": {"temperature": 0.3, "top_p": 0.95, "top_k": 64, "repeat_penalty": 1.0},
                   "note": "Gemma 이용약관 모델(공개 배포 파일에는 넣지 않음, 개인용 전부 포함 판에만 들어감). 약관에 성적 콘텐츠 제한 조항이 있으니 확인 후 사용"},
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
    "gemma4-26b-heretic": {"kind": "mt", "engine": "llm", "name": "Gemma 4 26B-A4B ultra-uncensored heretic (시험)",
                           "short": "Gemma4-26B-H", "role": "번역(범용 대형 모델)",
                           "repo": "llmfan46/gemma-4-26B-A4B-it-ultra-uncensored-heretic-GGUF", "dir": "gemma-4-26b-a4b-heretic",
                           "check": "gemma-4-26B-A4B-it-ultra-uncensored-heretic-Q4_K_M.gguf",
                           "files": ["gemma-4-26B-A4B-it-ultra-uncensored-heretic-Q4_K_M.gguf", "README.md"],
                           "size": "16.8GB", "license": "Apache 2.0", "fit": True,
                           "gen": {"temperature": 0.3, "top_p": 0.95, "top_k": 64, "repeat_penalty": 1.0},
                           "note": "heretic 방식 검열 해제(거부 3/100, 원본과 차이 KL 0.12). MoE(실제 계산 4B)"},
    "gemma4-31b-heretic": {"kind": "mt", "engine": "llm", "name": "Gemma 4 31B ARA heretic (시험)", "short": "Gemma4-31B-H",
                           "role": "번역(범용 대형 모델, 느림)", "repo": "mradermacher/gemma-4-31B-it-ARA-heretic-GGUF",
                           "dir": "gemma-4-31b-ara-heretic", "check": "gemma-4-31B-it-ARA-heretic.Q4_K_M.gguf",
                           "files": ["gemma-4-31B-it-ARA-heretic.Q4_K_M.gguf", "README.md"],
                           "size": "18.7GB", "license": "Apache 2.0", "fit": True,
                           "gen": {"temperature": 0.3, "top_p": 0.95, "top_k": 64, "repeat_penalty": 1.0},
                           "note": "Gemma 4 31B(일반 구조) 검열 해제판. 12GB 그래픽카드에 다 들어가지 않아 일부를 CPU 로 돌려 느림"},
    # DeepSeek 답을 학습한 증류 모델 2개(Apache 2.0, 무료, 시험용). 생각 출력은 translate.py 에서 끈다.
    "ds4pro-9b": {"kind": "mt", "engine": "llm", "name": "DeepSeek-V4-Pro 증류 Qwen3.5-9B 검열 해제 (시험)", "short": "DS4Pro-9B",
                  "role": "번역(DeepSeek 증류, 빠름)", "repo": "mradermacher/DeepSeek-V4-Pro-Qwen3.5-9B-UNCENSORED-heretic-GGUF",
                  "dir": "deepseek-v4-pro-qwen3.5-9b-heretic", "check": "DeepSeek-V4-Pro-Qwen3.5-9B-UNCENSORED-heretic.Q4_K_M.gguf",
                  "files": ["DeepSeek-V4-Pro-Qwen3.5-9B-UNCENSORED-heretic.Q4_K_M.gguf", "README.md"],
                  "size": "5.8GB", "license": "Apache 2.0", "fit": True,
                  "gen": {"temperature": 0.3, "top_p": 0.8, "top_k": 20, "repeat_penalty": 1.0},
                  "note": "DeepSeek-V4-Pro 를 9B 에 증류, heretic 검열 해제(거부 3/100, 원본과 차이 KL 0.04)"},
    "ds4flash-27b": {"kind": "mt", "engine": "llm", "name": "Qwen3.8-27B + DeepSeek-V4-Flash 증류 검열 해제 (시험)", "short": "DS4Flash-27B",
                     "role": "번역(DeepSeek 증류, 느림)", "repo": "mradermacher/Qwen3.8-27B-3MPER0RR-abliterated-BF16-DeepSeek-V4-Flash-i1-GGUF",
                     "dir": "qwen3.8-27b-deepseek-v4-flash-abliterated",
                     "check": "Qwen3.8-27B-3MPER0RR-abliterated-BF16-DeepSeek-V4-Flash.i1-Q4_K_M.gguf",
                     "files": ["Qwen3.8-27B-3MPER0RR-abliterated-BF16-DeepSeek-V4-Flash.i1-Q4_K_M.gguf", "README.md"],
                     "size": "16.7GB", "license": "Apache 2.0", "fit": True,
                     "gen": {"temperature": 0.3, "top_p": 0.8, "top_k": 20, "repeat_penalty": 1.0},
                     "note": "Qwen3.8-27B 검열 해제판에 DeepSeek-V4-Flash 답을 학습. 12GB 그래픽카드에 다 들어가지 않아 일부를 CPU 로 돌려 느림"},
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
