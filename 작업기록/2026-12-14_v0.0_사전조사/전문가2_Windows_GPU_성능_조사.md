# 전문가 2: Windows 시스템·GPU 성능 최적화 조사 (2026-12-14, v0.0 사전조사)

표시 규칙: **[확인]** = 이 PC에서 명령으로 직접 확인 / **[자료]** = 웹 조사(출처 URL) / **[추정]** = 경험·계산에 따른 추정
조사 중 설치·다운로드·삭제·이동은 하지 않았다. 이 문서 한 개만 새로 만들었다.

---

## 1. 현재 환경 표

| 항목 | 값 | 근거 |
|---|---|---|
| GPU | NVIDIA GeForce RTX 4070 Ti, 12282 MiB, compute_cap **8.9 (Ada, sm_89)** | [확인] `nvidia-smi --query-gpu=name,driver_version,memory.total,memory.used,memory.free,compute_cap` |
| 드라이버 | 621.01 (CUDA 12.x·13.x 런타임 모두 구동 가능) | [확인] / 하위 호환은 [자료] |
| 평상시 VRAM 사용 | 2227 MiB 사용, **여유 9768 MiB (~9.5GB)** | [확인] |
| OS | Windows 11 Pro 10.0.26200 | [확인] |
| Python | 3.12.10 (시스템) | [확인] |
| 설치된 관련 패키지 | transformers 5.24.1, huggingface_hub 2.7.0, tokenizers 0.23.3, safetensors 0.8.0, sentencepiece 0.2.3, numpy 2.5.5, onnxruntime 1.32.0(CPU판), soundfile 0.14.0, PySide6 6.12.1(+Addons/WebEngine), **pyinstaller 6.22.3** | [확인] `pip list` |
| 미설치 | torch, ctranslate2, faster-whisper, llama-cpp-python, accelerate, bitsandbytes, qwen-asr, silero-vad | [확인] |
| FFmpeg | 9.0.1 gyan.dev full (PATH) | 코디네이터 확인 사항(재확인 생략) |
| RAM | 31GB | 코디네이터 확인 사항 |
| HF_HOME / HF_HUB_CACHE / TORCH_HOME / PIP_CACHE_DIR | **모두 미설정** → 기본값이 전부 C: | [확인] |
| HF 캐시 | `%USERPROFILE%\.cache\huggingface` 0.02GB. `models--Qwen--Qwen3-ASR-1.7B` 폴더는 있으나 0GB(빈 껍데기, 받다 만 흔적) | [확인] |
| 기타 캐시 | `~\.cache\torch` 0.79GB, pip 캐시 `C:\Users\lovse\AppData\Local\pip\cache` **약 4.0~4.3GB** | [확인] `pip cache info` |
| C: TEMP | `%TEMP%` 전체 25.5GB, 그중 **`%TEMP%\claude` 23.4GB** | [확인] |

### 드라이브 여유 공간 [확인]
| 드라이브 | 종류 | 여유 | 비고 |
|---|---|---|---|
| C: | 로컬 SSD(추정) | **4.9GB** | 시스템. 매우 위험 |
| D: | 로컬 4TB | **28.2GB** | 로컬 중 최대 여유 |
| G: | 로컬(USB 백업하드) 4TB | **18.2GB** | 프로젝트 위치 |
| F: 5.0 / L: 5.4 / J: 4.0 / E: 2.7 / H: 0 / I: 0.1 | 로컬 | 소량 | 사용 부적합 |
| U/V/W/X/Y/Z: | **NAS 네트워크 드라이브** (W: 30GB) | — | 모델·venv 두면 안 됨(DLL 로드·mmap 느림, 끊김 위험) |

### 다른 프로젝트의 torch 환경 (수정 안 함, 크기·버전만) [확인]
| 위치 | torch | 크기 |
|---|---|---|
| `AI_Watermark_Remover_1.0_Portable_...(원본코드)\.venv` | 2.11.0+cu128 (venv, Python 3.12.10) | 4.82GB |
| 같은 폴더 `.venv_iopaint` | 2.11.0+cu128 | 5.0GB |
| `LipSync AI\runtime` (embeddable Python 3.12 + torch/torchaudio/torchvision cu128 + PySide6 6.12.1 + numpy 2.5.5) | 2.11.0+cu128 | 5.09GB (torch 폴더만 4.11GB) |
| `LipSync AI\dist\Portable\StacyLipSyncAI_v1.4_Portable` | 2.11.0+cu128 | 6.85GB |
| `LipSync AI\dist\_이전버전\` (Portable v1.0~v1.3 + Setup v1.0~v1.3 + 초기 Portable, 총 9개) | 2.11.0+cu128 | **39.67GB** |

**재사용 판단 [추정]**
- LipSync의 `runtime\`은 이 프로젝트가 원하는 구조(embeddable Python 3.12 + torch 2.11 cu128 + PySide6 6.12.1)와 거의 같다. **개발 단계에서 이 runtime을 읽기 전용으로 빌려 실행 실험만 하는 것은 가능**하지만, 거기에 패키지를 추가 설치하면 LipSync 프로젝트를 오염시키므로 금지. 
- 권장: 새 프로젝트용 runtime은 별도로 만들되, **pip 캐시/HF 캐시를 D:로 옮겨 두고**, torch 휠은 같은 2.11.0+cu128을 써서 pip 캐시(4GB 안에 이미 있을 가능성 높음 — 미확인)를 재활용하면 재다운로드를 피할 수 있다.
- 하드링크로 torch 폴더를 공유하는 방법도 있지만(같은 G: 볼륨 안이면 가능) 한쪽 업데이트 시 다른 쪽이 깨지므로 비권장.

---

## 2. 권장 소프트웨어 스택 (버전 고정안)

| 계층 | 권장 | 이유 / 근거 |
|---|---|---|
| Python | **3.12.x (embeddable, 64bit)** | 시스템과 동일, 모든 후보 휠(cp312) 존재. LipSync와 같은 방식 [확인+자료] |
| PyTorch | **torch 2.11.0+cu128** (`--index-url https://download.pytorch.org/whl/cu128`) | 다른 프로젝트에서 이미 검증된 조합, sm_89 지원. 2.12부터 cu128 빌드가 빠지므로 2.11에서 고정하거나, 새로 가면 cu130 [자료: pytorch.org/get-started/previous-versions, github.com/pytorch/pytorch/releases]. Windows 휠은 CUDA 라이브러리 포함이라 휠 ~2GB, 설치 후 ~4.1GB [자료+확인] |
| ASR 엔진 A (Whisper 계열) | **faster-whisper 최신 + ctranslate2 4.8.x** | Windows x86-64 GPU 휠 공식 지원(CUDA 12.x) [자료: opennmt.net/CTranslate2/installation.html]. torch 없이도 동작 → 가장 가벼운 경로 |
| ASR 엔진 B (Qwen3-ASR) | **qwen-asr (transformers 백엔드), `attn_implementation="sdpa"`, dtype bfloat16** | vLLM 백엔드는 Windows 네이티브 미지원(WSL/Docker 필요), flash-attn은 선택 사항(README에서 주석 처리) [자료: github.com/QwenLM/Qwen3-ASR, pypi.org/project/qwen-asr]. 단, qwen-asr가 요구하는 transformers 버전과 설치된 5.24.1 충돌 여부는 **미확인** → 승인 후 별도 venv에서 확인 |
| 번역 LLM (GGUF) | **llama.cpp 공식 `llama-server.exe` (win-cuda-12.4-x64 zip + cudart zip)를 자식 프로세스로 실행**, Python은 HTTP(OpenAI 호환 API)로 호출 | 빌드 불필요, 프로세스 종료 = VRAM 100% 회수 보장, 크래시가 GUI로 전파되지 않음. zip ~319MB + cudart ~373MB [자료: github.com/ggml-org/llama.cpp/releases, rizamarhaban.com/cheatsheets/llama-cpp-windows.html] |
| (대안) llama-cpp-python | 공식 PyPI는 CPU판. CUDA판은 커뮤니티 휠(dougeeai 0.3.16 `cuda12.x/13.0 sm89 cp312`) | 비공식 휠 의존 → 배포 리스크. 비권장 [자료: github.com/dougeeai/llama-cpp-python-wheels] |
| 번역 (seq2seq: NLLB / MADLAD) | **CTranslate2로 변환(int8_float16)** | NLLB·MADLAD(T5) 모두 CTranslate2 지원, ASR A와 런타임 공유 [추정, 공식 지원 모델 목록 기준] |
| 양자화 | GGUF(Q4_K_M/Q5_K_M) 우선, 필요 시 bitsandbytes 0.50.x(Windows 공식 휠 있음) | bitsandbytes는 Windows 11 x86-64 CUDA 공식 지원 [자료: pypi.org/project/bitsandbytes]. **AutoAWQ는 2025-05 아카이브(유지보수 중단)** → AWQ 경로 비권장 [자료: hivebook 위키, 단일 출처]. GPTQ도 Windows 빌드 불안정 [추정] |
| VAD | silero-vad (ONNX, onnxruntime CPU로 충분) 또는 faster-whisper 내장 VAD | 설치된 onnxruntime 1.32.0 재사용 [추정] |
| GUI | PySide6 6.12.1 (LTS) | 설치됨 [확인] |
| 배포 | embeddable Python + runtime 폴더 방식 (LipSync와 동일), PyInstaller는 런처 exe 용도만 | 6장 참조 |

### Ada(sm_89) 정밀도 지원 [자료+추정]
- FP16, BF16, INT8 텐서코어 모두 지원(Ada는 FP8도 하드웨어 지원하나 Windows용 소프트웨어 경로가 거의 없음).
- CTranslate2: `compute_type="float16"` 또는 `"int8_float16"` 둘 다 사용 가능(INT8 비활성화는 sm120 Blackwell에만 해당) [자료: CTranslate2 releases].
- transformers: `torch_dtype=torch.bfloat16` 권장(FP16 오버플로 방지).

### CUDA DLL 문제와 해결 (faster-whisper / CTranslate2) [자료]
- 오류 예: `RuntimeError: Library cublas64_12.dll is not found or cannot be loaded` (cuBLAS 12 DLL을 찾을 수 없음), `Could not locate cudnn_ops64_9.dll` (cuDNN 9 DLL을 찾을 수 없음).
- 원인: `pip install faster-whisper`는 cuBLAS/cuDNN을 설치하지 않음. pip로 받은 `nvidia-*` 패키지 DLL은 `site-packages\nvidia\<pkg>\bin`에 있어 Windows DLL 검색 경로에 없음. `os.add_dll_directory()`만으로는 안 되고 **PATH 환경변수**에 넣어야 하는 사례가 보고됨. Windows에서는 DLL 누락 시 예외 없이 **프로세스가 즉사**할 수 있음.
- 해결: (1) `nvidia-cublas-cu12`, `nvidia-cudnn-cu12==9.*` 설치 후 모델 생성 전에 `os.environ["PATH"]`에 bin 폴더 추가, 또는 (2) torch cu128이 같이 있으면 `torch\lib`에 이미 cublas64_12.dll·cudnn*_9.dll이 있으므로 **torch를 먼저 import**하거나 `torch\lib`를 PATH 앞에 추가 → 추가 다운로드 0 [추정, torch Windows 휠이 CUDA DLL을 번들하는 사실에 근거].
- 출처: https://github.com/SYSTRAN/faster-whisper/issues/1726 , https://github.com/OpenNMT/CTranslate2/issues/1630 , https://github.com/jaredrhod/backtalk/issues/28 , https://runaihome.com/blog/cudnn-ops64-9-dll-error-fix-2026/
- **설계 반영**: GPU 사용 가능 여부를 **별도 자식 프로세스에서 먼저 시험**(작은 모델 로드)하고, 실패하면 CPU 모드로 진행. 본 프로세스가 즉사하지 않도록.

---

## 3. VRAM / RAM / 디스크 예산표

### 3-1. VRAM (사용 가능 ≈ 12GB − 화면 2.2GB − 여유 0.8GB = **약 9GB**) [추정]
| 구성 요소 | 정밀도 | 가중치 | 실행 중 최대(추정) |
|---|---|---|---|
| faster-whisper large-v3 / BuzzASR(CT2 변환 시) | float16 | ~3.1GB | **~4GB** (beam 5, batch 1) |
| 같은 모델 | int8_float16 | ~1.6GB | ~2.5GB |
| Whisper large-v3 (transformers) | fp16 | ~3.1GB | ~4.5GB |
| Qwen3-ASR-1.7B (transformers, sdpa) | bf16 | ~4.0GB(오디오 인코더 포함) | **~5~6GB** (긴 청크일수록 증가) |
| Qwen3-ForcedAligner-0.6B | bf16 | ~1.3GB | ~2GB |
| Qwen 계열 7~8B GGUF Q4_K_M (llama-server) | Q4 | ~4.7GB | ~5.5~6GB (ctx 4096) |
| Hy-MT/Qwen 30B-A3B MoE GGUF Q4 | Q4 | ~17~18GB | **12GB에 다 안 들어감** → 일부 레이어/expert CPU 오프로드 필요, 느림 |
| MADLAD-400-7B (CT2 int8) | int8 | ~7.5GB | ~8.5GB |
| NLLB-200 1.3B/3.3B (CT2 int8) | int8 | 1.4 / 3.4GB | ~2 / ~4GB |
| CUDA 컨텍스트(프로세스당) | — | — | ~0.3~0.5GB |

**결론**: ASR(4~6GB) + 7B 번역 LLM(5.5~6GB) **동시 상주는 9GB 예산을 넘는다** → **순차 로드/해제가 기본**. 동시 상주가 가능한 조합은 "Whisper int8(2.5GB) + NLLB 1.3B(2GB)" 같은 경량 조합뿐.

### 3-2. RAM (31GB) [추정]
- 모델 로딩 시 일시적으로 가중치 크기만큼 RAM 사용(safetensors mmap). 7B GGUF 로드 시 ~5GB, Qwen3-ASR ~4GB.
- 30B-A3B를 CPU 오프로드하면 RAM 12GB 이상 → 가능은 하지만 다른 작업과 경합.
- 2시간 영상 16kHz mono float32 = 2h×3600×16000×4B ≈ **460MB** → 전체를 메모리에 올리지 말고 청크 단위 처리.

### 3-3. 디스크 필요량 [추정, 자료 혼합]
| 항목 | 용량 |
|---|---|
| embeddable Python + torch 2.11 cu128 + torchaudio + transformers 등 | 5~5.5GB (LipSync runtime 5.09GB 실측 기준) |
| ctranslate2 + faster-whisper | ~0.1GB (torch의 CUDA DLL 재사용 시) / 독립 시 +cuBLAS·cuDNN ~1.5GB |
| llama.cpp CUDA zip + cudart (압축 해제 후) | ~1.2GB |
| 설치 중 pip 다운로드 캐시(일시) | +2.5~3GB (캐시를 D:로 돌리면 C: 영향 0) |
| Whisper large-v3 (CT2 fp16) | ~3.1GB |
| BuzzASR/korean (원본 safetensors ~3.1GB + CT2 변환본 ~3.1GB) | ~6.2GB (변환 후 원본 제거 시 3.1GB) |
| Qwen3-ASR-1.7B + ForcedAligner-0.6B | ~4.7 + ~1.8 = ~6.5GB |
| Qwen 7~8B GGUF Q4_K_M | ~5GB |
| MADLAD-400-7B (원본 ~30GB fp32 → CT2 int8 ~7.5GB) | 변환 시 일시 **~40GB 필요** → 사실상 불가, 이미 변환된 CT2 int8 판을 받아야 함 |
| 30B-A3B GGUF Q4 | ~18GB |
| 작업 임시(추출 WAV 2시간 ≈ 230MB, 청크·로그) | ~1GB |
| **합계: 최소 구성 (runtime + Whisper 1종 + 7B GGUF 1종)** | **~15GB** |
| **합계: 비교 실험 구성 (Whisper + BuzzASR + Qwen3-ASR + 7B GGUF + NLLB)** | **~30GB** |

→ **G: 여유 18.2GB로는 최소 구성만 겨우 가능, 비교 실험은 불가.** D:(28.2GB)를 모델 저장소로 쓰거나, 아래 7장의 정리로 공간을 확보해야 한다.

---

## 4. 모델 로딩·해제 설계안

```
ModelManager (싱글톤, 작업 스레드 전용)
 ├─ current: {"kind": "asr"|"mt", "name": ..., "handle": ...} 하나만 보관
 ├─ acquire(kind, name): 다른 모델이 올라와 있으면 release() 후 로드
 ├─ release():
 │    torch 모델 → model.to("cpu")는 하지 말고 바로 del → gc.collect() → torch.cuda.empty_cache()
 │                 → torch.cuda.synchronize(); 로그에 torch.cuda.memory_reserved() 기록
 │    CTranslate2 → model.unload_model() 또는 del + gc.collect() (CT2는 자체 캐싱 할당자, empty_cache 영향 없음)
 │    llama-server → 프로세스 종료(terminate → 5초 후 kill). 가장 확실한 해제
 └─ 정책: "ASR 전체 파일 끝까지 → 해제 → 번역 전체 → 해제" (파이프라인 단계 단위 순차)
```
- 파일 여러 개 일괄 처리 시: **모든 파일 ASR 먼저 → 번역 일괄** 순서로 모델 교체 횟수를 최소화(로드 비용 10~40초/회) [추정].
- 무거운 추론은 **QThread가 아닌 별도 프로세스(multiprocessing spawn 또는 subprocess)** 에서 실행 권장: (1) CUDA DLL 문제로 즉사해도 GUI 생존, (2) 프로세스 종료로 VRAM·RAM 누수 완전 회수, (3) 취소 버튼 = 프로세스 종료로 단순화. GUI↔워커는 JSON 줄 단위 진행 메시지.
- `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True` — Windows에서 지원 여부가 버전마다 달라 **미확인**, 승인 후 측정 시 확인.
- 동시 상주 허용 조건: 시작 시 `torch.cuda.mem_get_info()`로 여유를 재고, 두 모델 예상치 합 + 1GB 여유가 될 때만 허용(설정에서 "빠른 모드"로 노출).

## 5. OOM·CPU 대체 설계안

| 단계 | 조치 |
|---|---|
| 사전 점검 | 로드 전 `mem_get_info()` 여유 < 모델 예상치 → 바로 낮은 정밀도(int8)나 작은 모델 제안 |
| 1차 OOM (`torch.cuda.OutOfMemoryError` / CT2 `RuntimeError: CUDA failed with error out of memory` = "CUDA 메모리 부족") | 해제 후 batch_size 절반, beam_size 5→1, 청크 길이 30s→15s로 재시도 |
| 2차 OOM | compute_type float16 → int8_float16 (CT2), bf16 → 8bit(bitsandbytes) |
| 3차 | CPU 대체: CT2 `device="cpu", compute_type="int8"` (Whisper large-v3 CPU는 RTF 1 이상으로 매우 느림 → 사용자에게 예상 시간 표시 후 확인), llama-server는 `-ngl` 레이어 수를 줄여 부분 오프로드 |
| 공통 | 실패한 청크 번호를 기록, 완료된 청크 결과는 디스크에 즉시 저장(재시작 시 이어하기) |

## 6. 긴 파일 처리·메모리 누수 방지
- FFmpeg로 16kHz mono WAV를 **작업 폴더(G: 또는 D:)** 에 추출 → soundfile로 구간 읽기(전체 로드 금지).
- VAD(silero)로 발화 구간 탐지 → 최대 30초(Whisper)/Qwen3-ASR 권장 길이 단위로 병합 분할, 경계에 0.2~0.5초 여유.
- 청크마다 결과를 JSONL로 append(중단 시 이어하기, 메모리 누적 방지).
- 누수 방지: 청크 루프 안에서 텐서를 리스트로 보관하지 말 것, `torch.inference_mode()` 사용, N청크(예: 200)마다 `memory_allocated()`/프로세스 RSS 로그, 파일 단위로 워커 프로세스 재시작 옵션.
- 번역은 문장(자막 줄) 단위로 묶어 컨텍스트 2~3줄 포함, llama-server `ctx-size` 4096 고정(KV 캐시가 VRAM 주요 변수).

---

## 7. Windows 10 / 11 호환 위험
| 항목 | 내용 | 근거 |
|---|---|---|
| PySide6/Qt 6.12 | **Windows 10 1809 이상 지원**, 단 Qt 6.12가 Win10을 지원하는 **마지막 버전**(LTS, ~2031) | [자료: doc.qt.io/qt-6/windows.html, github.com/qbittorrent/qBittorrent/discussions/23998] → PySide6는 6.12.x에 고정 |
| Mica/Acrylic | Mica는 Win11 22H2+ 전용(DWM `DWMWA_SYSTEMBACKDROP_TYPE`), Win10에선 무시되거나 단색 | [추정] → 빌드 번호 22621 이상일 때만 켜고, 아니면 단색 배경 |
| bitsandbytes | PyPI 표기상 Windows 11 / Server 2022+만 명시 | [자료: pypi.org/project/bitsandbytes] → Win10 사용자에게는 GGUF 경로만 제공 |
| 고DPI | Qt6는 기본 Per-Monitor DPI v2. `QGuiApplication.setHighDpiScaleFactorRoundingPolicy(PassThrough)` 권장, 150%·175% 배율 테스트 | [추정] |
| 긴 경로·한글 경로 | 프로젝트 경로에 `▶`, 한글, 괄호, 공백 포함. 일부 네이티브 라이브러리(특히 C/C++ 로더, 오래된 FFmpeg 인자 처리)가 비ASCII 경로에서 실패할 수 있음. 실제로 venv의 pyvenv.cfg `command=` 줄이 깨진 문자로 저장된 것을 확인 | [확인: AI_Watermark_Remover .venv\pyvenv.cfg] → 모델·임시 경로는 **ASCII 전용 경로**(예: `D:\STT_Models`) 권장, FFmpeg는 subprocess 리스트 인자로 호출 |
| 드라이버 | CUDA 12.8 런타임 휠은 드라이버 ≥ 570 계열 필요 [추정]. 이 PC(621.01)는 문제 없음. 배포 대상 PC는 시작 시 `nvidia-smi` 확인 후 낮으면 CPU 모드 안내 | |

---

## 8. 배포 구조안 (Portable)
**권장: embeddable Python + runtime 폴더 + 런처** (LipSync AI와 같은 방식, 이미 이 사용자 환경에서 검증됨)
```
음성인식자동번역_vX.Y_Portable\
 ├─ 음성인식자동번역.exe     ← 작은 런처(PyInstaller onefile 또는 C# 스텁), runtime\pythonw.exe app\main.py 실행
 ├─ runtime\                 ← embeddable Python 3.12 + site-packages (torch 포함 시 ~5GB)
 ├─ app\                     ← 우리 소스(.py)
 ├─ bin\ffmpeg.exe, bin\llama\llama-server.exe + CUDA DLL
 ├─ models\                  ← 비어 있음. 첫 실행 시 "모델 받기" 또는 사용자가 지정한 폴더 사용
 └─ settings.json            ← models_dir, temp_dir, hf_home 경로 저장
```
- PyInstaller로 torch까지 묶기는 비권장: 결과물 ~4~6GB, 빌드 시 C:/TEMP에 같은 크기 임시 파일 생성(현재 C: 4.9GB로 실패 위험), torch DLL 수집 누락 잦음 [추정].
- 크기: torch 포함 ~5.5~7GB(LipSync v1.4 Portable 6.85GB 실측 참고), **torch 없이 faster-whisper + llama-server만**이면 ~1.5~2GB [추정]. → Qwen3-ASR을 선택 기능으로 분리하면 "경량판/전체판" 두 가지 배포 가능.
- 모델은 배포물에 넣지 않고 별도 다운로드(오프라인 목표이므로 "모델 폴더 지정" + 오프라인 설치용 모델 zip도 지원). 실행 시 `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`.
- exe는 GitHub Releases에 승인 후 업로드(공통 규칙). 2GB 단일 파일 제한 → 분할 압축 필요 [자료 미확인, 추정].

---

## 9. 디스크 부족 대책 (제안만, 실행하지 않음)

### 9-1. 경로 재배치 (승인 후 사용자 환경변수 설정)
| 변수 | 제안 값 | 효과 |
|---|---|---|
| `HF_HOME` | `D:\AI_Cache\huggingface` | HF 모델이 C:로 가지 않음 |
| `PIP_CACHE_DIR` | `D:\AI_Cache\pip` | 설치 시 C: 소모 0 |
| `TORCH_HOME` | `D:\AI_Cache\torch` | |
| 앱 설정 `models_dir` | `D:\STT_Models` (ASCII) | |
| 앱 `temp_dir` | 작업 폴더 옆 `_work\` (G: 또는 D:) | `%TEMP%`(C:) 사용 금지 |

### 9-2. 공간 확보 후보 (사용자 확인 필요, 삭제가 아니라 `_삭제대기_...` 이동 규칙 준수)
| 후보 | 크기 | 비고 |
|---|---|---|
| `LipSync AI\dist\_이전버전\` 중 오래된 Portable/Setup 사본 | 최대 **39.7GB** (G:) | v1.4가 최신. 구버전 8~9개는 같은 torch 사본 반복. 사용자 판단 필요 |
| `%TEMP%\claude` | **23.4GB** (C:) | Claude Code 작업 임시 폴더로 보임. 현재 실행 중인 세션이 쓸 수 있으므로 모든 세션 종료 후 사용자가 확인 |
| pip 캐시 | ~4GB (C:) | `pip cache purge`는 **제안만**. 단, torch 2.11 cu128 휠이 들어 있다면 새 runtime 설치 전엔 남기는 편이 이득 |
| `%TEMP%`의 LipSync 시험 폴더 등 | ~1.8GB (C:) | |
| HF 캐시의 빈 `models--Qwen--Qwen3-ASR-1.7B` | 0GB | 정리 불필요, 받다 만 흔적 |

### 9-3. 필요 확보량 결론
- **C:** 최소 10GB 여유 유지 권장(Windows 업데이트·페이지파일·PyInstaller 빌드 임시). 현재 4.9GB → **+5GB 이상 확보 필요**.
- **모델·runtime 저장 드라이브(D: 권장)**: 최소 구성 15GB, 비교 실험 30GB + 여유 10GB = **약 40GB** 필요 → D: 28.2GB로 부족, **+12GB 이상** 확보 필요(또는 비교 실험 모델을 2개씩 교체하며 진행).
- G:는 소스·작업기록·결과 자막 용도로만 쓰고 모델은 두지 않는 것을 권장(18.2GB, USB 백업하드라 읽기 속도도 불리할 수 있음 — [추정]).

---

## 10. 예상 문제와 해결책
| 문제 | 해결 |
|---|---|
| `cublas64_12.dll` / `cudnn_ops64_9.dll` 미발견, 프로세스 즉사 | torch\lib를 PATH 앞에 추가, GPU 사전 점검을 자식 프로세스에서 |
| transformers 5.x와 qwen-asr 요구 버전 충돌 | 별도 runtime에서 버전 고정, 시스템 Python 건드리지 않음 |
| vLLM·flash-attn 없음 → Qwen3-ASR 속도 저하 | sdpa + bf16, 청크 길이 제한. 속도 불만족 시 Whisper(CT2) 우선 |
| 30B-A3B 번역 모델 VRAM 초과 | llama-server `--n-cpu-moe`/`-ngl`로 부분 오프로드, 기본 후보에서 제외 권장 |
| MADLAD-7B 변환에 디스크 ~40GB 필요 | 사전 변환된 CT2 int8 판 사용 또는 후보 제외 |
| 한글·특수문자 경로에서 네이티브 라이브러리 실패 | 모델·임시 경로 ASCII 전용, 입력 파일은 FFmpeg에 리스트 인자로 |
| 장시간 처리 중 VRAM 단편화·누수 | 단계별 프로세스 분리, 파일 단위 워커 재시작 |
| 화면/브라우저가 VRAM 2GB+ 점유, 다른 GPU 앱 실행 | 시작 시 `mem_get_info()` 측정 후 프로파일 자동 선택 |
| Win10 사용자 | PySide6 6.12 고정, Mica 조건부, bitsandbytes 경로 미제공 |

---

## 11. 승인 후 검증 계획
환경: D:에 별도 runtime(embeddable 3.12) 구성, 캐시 경로 D:로 지정 후 진행.

| 단계 | 내용 | 측정 지표 |
|---|---|---|
| V1 GPU 사전 점검 | torch 2.11 cu128 import, `torch.cuda.get_device_capability()==(8,9)`, bf16 matmul, CT2 `get_cuda_device_count()` | 성공/실패, 로드 시간 |
| V2 ASR 벤치 | 10분 한국어·영어·일본어 샘플 각 1개로 faster-whisper large-v3(fp16/int8_fp16), BuzzASR(CT2), Qwen3-ASR-1.7B(bf16, sdpa) | **RTF**(처리시간/오디오길이), **최대 VRAM**(`torch.cuda.max_memory_allocated` + `nvidia-smi --query-gpu=memory.used -lms 500` 로그), 로드 시간, CER/WER |
| V3 번역 벤치 | 같은 자막 300줄을 Qwen 7~8B GGUF Q4_K_M(llama-server), NLLB 1.3B(CT2) | 줄/초, 최대 VRAM, 품질 샘플 비교 |
| V4 순차 교체 | ASR→해제→번역→해제 10회 반복 | 해제 후 잔여 VRAM(기준선 대비 증가량 0 목표), 교체 1회당 시간 |
| V5 장시간 | 2시간 영상 1개 전체 파이프라인 | 30초 간격 VRAM·프로세스 RSS 기록 → **시간에 따른 증가 기울기**(누수 판정), 전체 RTF |
| V6 OOM 대체 | 의도적으로 VRAM 점유(더미 텐서 8GB) 후 실행 | batch 축소→int8→CPU 단계가 정상 동작하는지 |
| V7 배포 | Portable 폴더를 다른 경로(한글 경로 포함)로 복사 후 실행 | 첫 실행 성공 여부, 폴더 크기 |

---

## 출처
- PyTorch 이전 버전/설치: https://pytorch.org/get-started/previous-versions/ , https://github.com/pytorch/pytorch/releases , https://docs.astral.sh/uv/guides/integration/pytorch/
- CTranslate2 설치: https://opennmt.net/CTranslate2/installation.html , https://github.com/OpenNMT/CTranslate2/releases
- faster-whisper DLL 문제: https://github.com/SYSTRAN/faster-whisper/issues/1726 , https://github.com/OpenNMT/CTranslate2/issues/1630 , https://github.com/jaredrhod/backtalk/issues/28 , https://runaihome.com/blog/cudnn-ops64-9-dll-error-fix-2026/
- llama.cpp Windows 바이너리: https://github.com/ggml-org/llama.cpp/releases , https://rizamarhaban.com/cheatsheets/llama-cpp-windows.html
- llama-cpp-python 커뮤니티 휠: https://github.com/dougeeai/llama-cpp-python-wheels
- Qwen3-ASR: https://github.com/QwenLM/Qwen3-ASR , https://pypi.org/project/qwen-asr/ , https://huggingface.co/Qwen/Qwen3-ASR-1.7B
- bitsandbytes: https://pypi.org/project/bitsandbytes/ , https://github.com/bitsandbytes-foundation/bitsandbytes/releases
- AutoAWQ 아카이브: https://hivebook.wiki/wiki/bitsandbytes-8-bit-4-bit-quantization-for-pytorch (단일 출처, 재확인 필요)
- Qt Windows 지원: https://doc.qt.io/qt-6/windows.html , https://doc.qt.io/qtforpython-6/overviews/qtdoc-windows.html , https://github.com/qbittorrent/qBittorrent/discussions/23998

## 확인하지 못한 것
- pip 캐시 안에 torch 2.11 cu128 휠이 실제로 있는지(목록 조회 안 함)
- qwen-asr의 transformers 요구 버전, Windows 실동작(공식 문서에 Windows 언급 없음)
- 각 모델 VRAM 수치는 추정치 → V2~V3에서 실측으로 교체해야 함
- CTranslate2 4.8.x 휠의 cuDNN 번들 여부(자료 간 상충)

---

## 상호 검토 (전문가1 보고서에 대한 의견)

검토 대상: 전문가1의 1순위 조합 = Silero VAD + Qwen3-ASR-1.7B + Qwen3-ForcedAligner-0.6B + Hy-MT3-7B Q4_K_M GGUF (모델 약 11.7GB). D: 사용을 전제로 한다.

### 내가 faster-whisper를 1순위로 둔 근거 (비교 기준)
- Windows에서 오래 검증됐다. 알려진 문제는 cuBLAS/cuDNN DLL 경로 하나뿐이고 해결법도 정해져 있다 [자료].
- torch가 필요 없다. 배포 runtime이 약 1.5~2GB로 끝나고, torch를 넣으면 약 5.5GB다.
- CPU로 대체할 때 CT2 int8이 실용적인 속도를 낸다. OOM이 나거나 GPU가 없는 PC에서도 쓸 수 있다.
- VRAM이 적게 든다(large-v3-turbo는 2~3GB). 그래서 번역 모델과 함께 올릴 여지가 있다.
- 단, 이 근거는 **안정성·배포 관점**이다. 한국어·일본어 인식 품질과 욕설 보존에서는 전문가1의 근거가 더 구체적이다.

### Windows·VRAM·디스크 관점의 실행 가능성
| 항목 | 판단 |
|---|---|
| Windows | Qwen3-ASR는 transformers 백엔드로 가능하다. 다만 vLLM이 없으면 속도가 떨어지고, flash-attn 대신 sdpa를 쓴다. Hy-MT3는 `hy_v3` 아키텍처라 최신 llama-server 빌드(b12244 이상)가 필요한데, 공식 Windows CUDA zip이 있으므로 가능하다. |
| VRAM | 순차 로드를 전제로 하면 단계별 최대치는 이렇다: Qwen3-ASR 5~7GB, Hy-MT3-7B Q4 6~7GB. 각각 사용 가능한 9GB 안에 들어간다. **위험 지점**은 `return_time_stamps=True`로 ASR과 Aligner를 함께 올릴 때다(7~10GB 추정). 예산 경계에 걸리므로 "ASR 전체 → ASR 해제 → Aligner 전체" 3단계로 나누는 설계를 권장한다. |
| 디스크(D: 28.2GB) | 모델 11.7GB + torch runtime 약 5.5GB + llama-server 약 1.2GB + 작업 임시 약 1GB ≈ **19.4GB**로 들어간다. 남는 약 8.8GB로 비교용 faster-whisper turbo(1.6GB)를 넣을 수 있다. 하지만 BuzzASR나 30B-A3B를 추가하면 들어가지 않는다. pip·HF 캐시도 D:로 돌려야 한다. C:는 그대로 위험하다. |

### 동의하는 점
- 단계별 로드·해제가 필수라는 결론(내 3장 결론과 같다).
- Hy-MT3-7B Q4_K_M를 llama.cpp GGUF로 실행하는 것. Apache 2.0이고 12GB GPU에 맞는 현실적인 크기다. 30B-A3B는 이 PC의 디스크와 VRAM으로는 기본 후보에서 빼야 한다.
- 한국어·일본어 타임스탬프 정밀도(ForcedAligner AAS 37~42ms)는 자막 품질에 직접 이득이다.
- Whisper의 별표 치환 위험은 실제 보고가 있어 무시할 수 없다. faster-whisper에서는 `suppress_tokens`에 `*` 계열 토큰을 추가해 일부 완화할 수 있다고 보지만 [추정], 근본 해결은 보장되지 않는다.

### 반대하거나 우려하는 점
1. **`pip install qwen-asr --no-deps`는 Portable 배포에서 위험하다.** 의존성 검증을 건너뛰므로 재현 가능한 잠금 파일(`requirements.lock`, 해시 포함)과 import 자가 점검이 반드시 있어야 한다. Issue #138에는 **transformers 5.3~5.4 백엔드에서 정확도가 크게 떨어졌다**는 보고가 있다. 설치된 5.24.1에서 정확도가 4.57.6 기준과 같은지 **실측하기 전에는 1순위로 확정하면 안 된다.**
2. torch 의존이 생긴다. 배포 크기가 약 4GB 늘고, CPU 대체가 사실상 불가능해진다(1.7B를 torch CPU로 돌리면 매우 느릴 것으로 추정). OOM이 나거나 GPU가 없는 PC에서는 대체 엔진이 따로 필요하다.
3. 모델 크기 합계 11.7GB는 다운로드·저장 기준이다. 실행 runtime과 캐시를 합치면 약 19GB가 되므로 사용자 안내 문구에 이 수치를 써야 한다.

### 최종 권고
- **품질 1순위 = 전문가1 조합(Qwen3-ASR + Aligner + Hy-MT3-7B Q4)을 조건부로 채택한다.** 조건은 승인 후 V2 벤치마크 통과다. 이 PC의 transformers 5.x 환경에서 CER/WER가 공식 수치 근처로 나오는지, 최대 VRAM이 9GB 이하인지, 자체 욕설 테스트셋의 보존율을 확인한다.
- **faster-whisper large-v3-turbo(CT2)는 2순위·대체 엔진으로 함께 넣는다.** 용도는 CPU 대체, OOM 대체, 저사양·경량판 배포다. ASR은 공통 인터페이스 뒤에 두 엔진을 꽂는 구조로 만든다.
- 설치는 D:의 **전용 runtime**에 하고 버전을 잠근다. 시스템 Python과 LipSync runtime은 건드리지 않는다. Qwen 경로가 V2에서 실패하면 1·2순위를 바로 바꾼다.
