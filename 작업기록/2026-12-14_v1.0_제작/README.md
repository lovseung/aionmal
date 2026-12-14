# Stacy Onmal AI Ver 1.0 제작 기록 (2026-12-14)

## 현재 상태
- 배포 방식: 사용자 결정(B안) — Portable·Setup 모두 AI 모델 4개 포함, 설치 직후 인터넷 없이 동작
- 코드: 최신 커밋 `a83e56a` (push 완료, HEAD = origin/main)
- Portable 빌드 완료: `dist\Portable\StacyOnmalAI_v1.0_Portable` (29,434개 파일, 19.6GB, 모델 12.4GB 하드링크)
- Setup 빌드 완료: `dist\Setup\` (.exe + .bin 9개, 가장 큰 조각 1.86GB)
- **Release 파일 만들기 중단됨**: 메모리 부족으로 Claude Code 가 빌드 프로세스를 멈춤. `dist\Release\v1.0` 에 zip 8개만 생기고 마지막 zip 은 완성되지 않았을 수 있음. 큰 파일 조각·SHA256SUMS·복원 스크립트는 아직 없음

## 시험 결과 (실제로 돌린 것)
| 시험 | 결과 |
|---|---|
| 단위 시험 13개 | 통과 |
| 업데이트 시험 3종(모델 적용·손상 거부·되돌리기, 코드 적용·거부·되돌리기, 화면 흐름+자동 되돌리기) | 통과 |
| 취소 시험: 인식 중 | 통과(자식 프로세스 남지 않음) |
| 취소 시험: 41분 영상 번역 중 | 통과(llama-server 포함 3개 종료, GPU 11.6GB → 2.4GB) |
| Portable 빌드 전 모델 4개 해시 검사 | 통과 |
| Setup 한글 경로 조용한 설치 | 성공(937초, 19.63GB, 제거 정보·시작 메뉴 등록) |
| 설치본 `onmal.verify` 무결성 검사 | 모두 정상(114초) |
| 설치본 시작 메뉴 바로가기 실행 | 창 "Stacy Onmal AI 1.0" 표시, 정상 종료(캡처 `캡처\setup_installed.png`) |
| 설치본 오프라인 시험(모델 4개 자체 점검 + 2개 파일 처음부터 끝까지) | 통과, 감시한 프로세스 36개 외부 연결 0건 |
| 설치본 조용한 제거 | 성공(설정 폴더만 남음, 제거 정보·시작 메뉴 지워짐) |

- 오프라인 시험 방법: 관리자 권한이 없어 방화벽은 못 씀 → HTTP 프록시를 닿지 않는 주소로, Hugging Face 오프라인 설정, psutil 로 1초마다 연결 감시

## 아직 안 한 것 (이어서 할 일)
1. `dist\Release\v1.0`(미완성)을 `_삭제대기_<시각>\` 로 옮기고 `python installer/build.py release` 다시 실행 — **사용자 허락 후**(메모리 부족으로 멈췄던 작업)
2. Release 받은 파일 검사(`1_check_download.bat`)·Portable 복원(`2_restore_portable.bat`) 시험, 복원본 실행
3. Portable 본 오프라인 시험(`tests\offline_check.py`)
4. 문서 마무리 후 커밋·push, GitHub Release v1.0 만들고 파일 이름·크기 비교
5. 작업 폴더 이름에 날짜·시각 붙이기(세션이 폴더를 쓰는 중이라 미룸)

## 알려진 한계
- 프로그램 업데이트 확인: 저장소가 비공개라 기본 주소가 404 → 한국어 안내만 나옴. 공개 위치가 필요
- Hy-MT3 가 원문에 없는 욕설을 덧붙이는 경우가 있음(예: "Fucking delicious")
- 정렬: 한 음절 "이"가 1.8초 일찍 잡힌 사례 1건
