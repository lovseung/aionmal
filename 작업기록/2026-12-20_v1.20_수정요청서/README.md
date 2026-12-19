# 2026-12-20 — 수정 요청서 3건(편집기·모델·음성 인식·싱크 / 자연화·학습 / 쉬운 사용)

## 현재 상태
- 버전: Ver 1.22 (A·B·F1단계 끝). 에이전트 2명: 주 1명(코드·UI·시험·모델 정리), 하위 1명(QLoRA 학습 조사, 읽기 전용, 끝남).
- 사용자 결정(2026-12-20): 번역 모델만 정리(음성 모델 유지) · 목록 확인 후 실제 삭제 · 단계별 진행 · 학습 조사만 하위 에이전트 · 순서 B → 자연화(F1) → C → D → E → 학습(F2) · UI/UX 쉬운 사용은 모든 단계 공통 기준(CLAUDE.md 3-3).

## 완료 — A단계(요청서 1·2·3·5·6번)
- 1 감탄사 줄 번역 비움(`translate.py`), AI 교정이 그 줄을 채우지 않음(`review.py`). 원인: 단독 감탄사 줄에 원문을 복사하고 있었음.
- 2 파형 세로 크기(`wave.py` VZOOMS, −/+·Alt+휠, `wave/vzoom` 기억).
- 3 재생 중인 줄 노란 테두리·바탕(`gui.py` MultiLineDelegate.play_row). 상태 칸 색은 덮지 않음.
- 5 겹침 방지 `edit.fit_timing`·`edit.shift_fit` 로 시간 편집 경로 모두 통일(표·편집 영역·F9~F12·±ms·파형 끌기 미리보기·시간 이동·새 줄).
- 6 파형에서 새 자막(구간+Insert, 재생 위치+Insert, 오른쪽 클릭) → 표 글자 칸 바로 입력(`gui.type_new_row`).
- 시험: 단위 56, `tests/gui_v120_check.py` 36(설정 폴더 사본 사용 — 사용자 설정 파일 안 건드림), 편집 68, 전문 편집 34, AI 교정 26, gui_smoke 통과.

## 알려진 오류(이번 변경 전부터 있던 것 — 변경 전 코드 8152768 로 같은 시험을 돌려 똑같이 실패 확인)
- gui_layout_check: '재실행 후 크기 복원: 가로 세 칸(왼쪽↔가운데)' [383, 838, 675] → [383, 799, 675].
- gui_wave_drag_check: '[파형 부분, 왼쪽으로 밀기] 놓은 뒤 위치 유지(±60ms)' 영상 31.937 / 기대 32.0(10fps 시험 영상의 프레임 단위 이동으로 보임, 미확인).

## 완료 — B단계(요청서 8·12번, Ver 1.21)
- 번역 모델 7개 목록·디스크에서 삭제(폴더 10개, 133.9GB, G: 남은 공간 51→176GB). 유지 5개 모두 실제 번역 통과(시간·그래픽 메모리는 CHANGELOG 1.21).
- 모델 상세 설명 `onmal/model_info.py`(근거·미확인 표시), 생각 모드 체크 상자(Gemma 4 12B·26B, Qwen4 35B). 생각 모드 빈 답 결함을 실측으로 찾아 고침(그 줄만 생각 없이 다시).
- 남은 것: 영어·일본어 번역 품질 비교(같은 원문으로 5개 모델)는 아직 없음 → 모델 설명의 Gemma 4 26B 적합도는 '미확인'. D단계 뒤 통합 추천 표에서 다시.

## 완료 — F1단계(두 번째 요청서 번역 방식·자연화, Ver 1.22)
- 메인 화면 번역 방식 3가지 + 2차 자연화(review.naturalize 가 AI 교정 경로 재사용). 실제 모델 2단계 번역 실측 통과(CHANGELOG 1.22).
- 남은 것: 교정 결과를 표에서 1차 번역과 비교해 보는 화면은 없음(tr_raw 만 저장) → F2 수정 데이터·비교 화면에서.

## 작업 중 사고와 처리
- B단계: Qwen4(35GB) 복사와 큰 모델 시험을 같은 하드디스크에서 동시에 돌려 Hy-MT3 30B 시작 시간 초과, 이어 RAM 부족으로 Claude Code 가 백그라운드 작업 3개를 강제 종료(복사 중간 파일 남음). 시험 서버 1개(PID)만 닫고 복사를 이어서 끝낸 뒤 SHA-256 일치 확인, 큰 모델은 하나씩 따로 시험해 모두 통과. 사용자 프로그램(ollama, HD-Player)은 건드리지 않음.
- 시험 첫 실행이 한글 출력 오류로 멈추면서 사용자 `config/settings.ini` 에 `[wave] vzoom` 값을 남김 → 그 두 줄만 지워 복원. 이후 시험은 설정 폴더 사본을 씀. 기존 시험 실행 전후에는 settings.ini 를 백업·복원.
- QTest.keyClicks 로 한글을 넣으면 Qt 가 프로세스를 끝냄(기존 기록과 같음) → insertPlainText 사용.

## QLoRA 조사 결과(하위 에이전트)
- runtime: torch 2.11.0+cu128 있음, peft·trl·bitsandbytes·unsloth 없음. transformers 4.57.6 고정(Qwen3-ASR) → 학습 환경은 runtime 과 분리 필수.
- 표준 QLoRA 현실적: Gemma 4 12B 검열해제(원본 huihui-ai/…-12B-it-qat-q4_0-unquantized-abliterated 23.9GB), Hy-MT3-7B(tencent/Hy-MT3-7B 15GB). MoE 3종은 표준 불가, Unsloth GGUF 학습(기존 GGUF 고정, LoRA 만, Windows 지원)으로 가능성 — 실측 필요.
- 결과 적용: convert_lora_to_gguf.py → llama-server `--lora`(현재 b13171 에 옵션 있음).

## 이어서 할 일
3. C(7 선택 구간 번역, 4 교정 도구에 플레이어·파형) → D(9 음성 인식: Whisper large-v3, WhisperX, Kotoba-Whisper-v2.1, ReazonSpeech-k2-v2, Montreal Forced Aligner 추가 — Qwen3-ForcedAligner 는 이미 있음) → E(10 싱크 보정, 설계 승인 먼저) → F2(수정 데이터 저장·검수·QLoRA).
4. 마지막: 처음 쓰는 사람 관점 사용성 점검, Portable 갱신·폴더 이름, 최종 보고.
