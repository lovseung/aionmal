# HoDol Onmal AI (aionmal)

실행 파일은 `HoDol_Onmal_AI_v<버전>.exe`입니다. 업데이트하면 이름의 버전도 자동으로 바뀝니다. Ver 1.32까지의 이름은 `StacyOnmalAI.exe`였고, 업데이트하면 새 이름으로 바뀝니다.

AI 음성인식 자동번역 프로그램입니다. 영상·음성 파일을 내 PC의 GPU로 인식하고 원하는 언어로 번역해, 원문·번역 자막(SRT/VTT/TXT)을 만듭니다. Windows 10/11용입니다.

- 버전: **Ver 1.2** (2026-12-15). 변경 내역은 [CHANGELOG.md](CHANGELOG.md)에 있습니다.
- 모든 처리는 내 PC에서만 이루어집니다. 기본 AI 모델 6개(인식 3·정렬 1·번역 2)가 배포 파일에 들어 있어 설치 직후 인터넷 없이 동작합니다. 큰 번역 모델은 프로그램의 ‘모델’ 창에서 받습니다.
- 욕설·비속어·성적 표현을 순화하거나 생략하지 않고 원문 그대로 인식·번역하는 것을 목표로 합니다. 한계는 아래에 적었습니다.

## 받기와 설치
GitHub 파일당 2GB 제한 때문에 나눠 올립니다. 필요한 묶음의 파일을 **모두 같은 폴더에** 받으세요.
- **Setup(설치형)**: `StacyOnmalAI_Setup_v1.2.exe` 와 `StacyOnmalAI_Setup_v1.2-*.bin` 전부 → `.exe` 실행
- **Portable(무설치)**: `StacyOnmalAI_v1.2_Portable_part*.zip`, `*_big*.part*` 조각 전부, `restore_manifest.json`, `restore_portable.ps1`, `2_restore_portable.bat` → `2_restore_portable.bat` 실행(검사 → 압축 풀기 → 조각 잇기 → 모델 검사까지 자동)
- 어느 쪽이든 `SHA256SUMS.txt` 와 `1_check_download.bat` 을 함께 받아 실행하면 받은 파일이 손상되지 않았는지 검사합니다.

## 사용법
1. `HoDol_Onmal_AI_v<버전>.exe`를 실행합니다(Ver 1.2를 막 받았다면 `StacyOnmalAI.exe`).
2. 영상·음성 파일을 왼쪽 목록에 끌어다 놓습니다.
3. 원본 언어(자동 감지 가능)와 번역할 언어를 고르고 **인식 + 번역**을 누릅니다.
4. 가운데 표에서 원문과 번역을 확인하고, 필요하면 칸을 두 번 눌러 고칩니다. ⚠ 표시는 확인이 필요한 구간입니다.
5. 표의 줄을 누르면 오른쪽 플레이어가 그 대사부터 재생합니다(Space 재생/멈춤, PgUp/PgDn 이전/다음 자막).
6. **저장**에서 원문·번역·2줄 자막을 SRT/VTT/TXT로 저장합니다.
- 진행 중에는 **일시정지 / 정지 / 취소**를 쓸 수 있습니다. 정지하면 그때까지 번역한 줄은 남깁니다.
- **번역 지시문 · 용어집**에서 수위, 마침표 빼기, 문체, 자유 지시문, 등장인물 정보, 용어집을 정합니다.
- 자세한 설명은 프로그램의 **사용법**(F1)과 각 단추에 마우스를 올리면 나오는 말풍선에 있습니다.

## 권장 사양
- NVIDIA GPU(VRAM 8GB 이상 권장, 개발 PC는 RTX 4070 Ti 12GB)
- RAM 16GB 이상
- 디스크: 약 31GB(프로그램 약 7.6GB + 기본 AI 모델 약 23.5GB). Portable 은 받은 파일과 푼 파일이 잠시 함께 있어 약 62GB 필요. 큰 번역 모델은 하나에 7~18GB 더
- GPU가 없거나 메모리가 부족하면 CPU로 처리합니다. 다만 매우 느립니다.

## 모델과 라이선스
| 역할 | 모델 | 라이선스 |
|---|---|---|
| 음성 인식(기본) | Qwen3-ASR-1.7B | Apache 2.0 |
| 시각 정렬 | Qwen3-ForcedAligner-0.6B | Apache 2.0 |
| 음성 인식(가벼운 대체) | faster-whisper large-v3-turbo | MIT |
| 음성 인식(고정밀, 14개 언어) | Cohere Transcribe 2.0 | Apache 2.0 |
| 번역(기본) | Gemma 4 12B 검열 해제 Q4_K (llama.cpp) | Apache 2.0 |
| 번역(가벼움) | Hy-MT3-7B Q4_K_M (llama.cpp) | Apache 2.0 |
| 번역(선택, 모델 창에서 받기) | Hy-MT3-30B-A3B · Gemma 4 26B-A4B 검열 해제 · Qwen4-35B-A3B 검열 해제(생각 모드 지원) | Apache 2.0 |

## 업데이트
프로그램을 켤 때 새 버전이 있으면 안내 창이 뜹니다(지금 업데이트, 나중에, 이 버전 건너뛰기, 1주일간 표시하지 않음, 자세한 내역 보기).

머리글의 **업데이트 확인** 단추를 누르면 바로 확인합니다. 프로그램과 AI 모델의 새 버전을 따로 보여 주고, 고른 것만 설치합니다. 기존 버전은 `_backup` 폴더에 보관하며, 설치 뒤 검사에 실패하면 자동으로 되돌립니다.

시험 결과와 알려진 한계는 `작업기록/2026-12-14_v1.0_제작/README.md`, `작업기록/2026-12-14_v1.2_제작/README.md`에 있습니다.

## 개발
- 실행 환경 만들기: `python installer/setup_runtime.py`
  - embeddable Python, 패키지, FFmpeg, llama.cpp를 준비합니다.
- 실행: `runtime\python.exe -m onmal`
- 배포 파일 만들기: `python installer/build.py portable|setup|release` (기본 묶음)
- 모든 모델(11개, 약 100GB)을 넣은 Portable(작업 폴더 전용, GitHub 에 올리지 않음): `ONMAL_BUNDLE=all python installer/build.py portable`
- 작업 지침: [CLAUDE.md](CLAUDE.md)
