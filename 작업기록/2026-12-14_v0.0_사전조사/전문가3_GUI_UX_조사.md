# 전문가 3: GUI/UX 및 품질검증 조사 — 음성인식 자동번역 (v0.0 사전조사)

- 작성: 2026-12-14 07:31 (Claude, 전문가 3 역할)
- 범위: 기존 Stacy 프로그램 GUI 분석, 참고 사례, 프레임워크 비교, 화면안, 작업 흐름, 디자인 토큰, Win10/11·DPI·다중 모니터, 품질검증 계획
- 표기 규칙: **[자료]** = 출처 URL이나 실제 파일로 확인한 사실, **[제안]** = 이 문서의 제안, **[추정]** = 확인하지 못한 판단
- 다른 프로젝트 파일은 읽기만 했고 수정하지 않았습니다. 설치나 다운로드도 하지 않았습니다.

---

## 0. 핵심 결론 (요약)

1. **프레임워크 [제안]:** PySide6 6.12.1(설치됨) + `Fusion` 스타일 + 직접 쓴 QSS(토큰으로 다크/라이트 두 벌 생성)를 권장합니다. 이 방식은 Stacy LipSync AI가 이미 쓰는 방식이라 코드와 디자인을 그대로 이어받을 수 있습니다.
2. **QFluentWidgets 비권장 [자료+제안]:** 비상업용은 GPLv3이고 상업용은 유료 라이선스입니다. GPLv3 라이브러리와 함께 배포하면 프로그램 전체를 GPLv3로 공개해야 할 수 있습니다. 배포 계획이 확정되기 전에는 쓰지 않는 편이 안전합니다.
3. **PyQtDarkTheme 사용 불가 [자료]:** 마지막 릴리스가 2022-12이고 Python 3.12 미만만 지원합니다. 이 PC의 Python은 3.12.10이라 설치되지 않습니다.
4. **Qt 내장 `windows11` 스타일 [자료]:** 이 PC의 PySide6 6.12.1에 있습니다(`QStyleFactory.keys()` → `windows11, windowsvista, Windows, Fusion`). Win11 전용이고 Win10에서는 동작하지 않습니다. QSS와 섞으면 결과가 불안정하므로 기본 스타일로는 쓰지 않습니다.
5. **화면 구성 [제안]:** 상단 헤더(브랜드·버전·모델 상태 칩), 왼쪽 파일 대기열, 가운데 원문|번역 구간 표, 오른쪽 선택 구간 편집기, 하단 진행·로그 패널. 모델 관리와 설정은 별도 창(대화상자)으로 둡니다. LipSync AI의 "헤더 + 카드 + 분할 창" 구조와 같습니다.
6. **기존 스타일과의 일관성 [자료]:** 이름 `Stacy <이름>` + `v버전` 배지, 맑은 고딕 우선 글꼴, 짙은 남색·회색 바탕에 주황 강조색, 모든 버튼 툴팁, 창 위치 저장과 화면 밖 보정(`ensure_on_screen`), `AppUserModelID = "Stacy.<앱>"`.

---

## 1. 사용자의 기존 프로그램 GUI 분석 [자료: 실제 파일]

### 1.1 Stacy LipSync AI — PySide6 (이번 프로젝트와 기술이 같아 가장 중요한 참고 대상)

근거 파일: `G:\▶ 내가 만든 프로그램들(원본 폴더)\LipSync AI (AI 영상싱크 자동조정)\lipsync\gui.py` (1316줄), `lipsync\version.py`, `CLAUDE.md` §9·§25

| 항목 | 확인 내용 (gui.py 줄 번호) |
|---|---|
| 프레임워크 | PySide6 위젯 + 직접 쓴 QSS 상수 `STYLE` (238~289행) |
| 스타일 | `QApplication.setStyle("Fusion")` (911행). 주석: "기본 Windows 스타일이 QSS와 섞여 선택 표시가 어긋나는 것을 방지" |
| 글꼴 | `font-family: 'Malgun Gothic', 'Segoe UI'; font-size: 13px` 로그와 편집 칸은 `Consolas, 'Malgun Gothic'` |
| 색 (다크 전용) | 바탕 `#14161C`, 헤더와 카드 `#1B1E27`, 선 `#2A2E3A`, 본문 글자 `#E6E8EE`, 보조 글자 `#8D93A5`, 입력칸 `#101218`, **강조 주황 `#FF7A45`**(마우스 올림 `#FF8F63`), 위험 `#FF8A80`/`#7A3A3A`, 선택 `#3A2F2A` |
| 상태 색 | 정상·설치됨 `#4CD964`, 주의·신뢰도 낮음 `#F2C94C`, 보정 대상 `#FF7A45` (367, 779, 1102~1112행) |
| 모양 | 카드 둥근 모서리 12px, 버튼 8px, 입력칸 6px, 버튼 여백 `7px 14px`, 진행 막대 14px |
| 버튼 종류 | `primary`(주황 채움), `ghost`(투명+테두리), `danger`(빨간 테두리), 기본(회색) |
| 레이아웃 | 헤더(제목 20px 굵게 + `v1.4` 주황 배지 + 한 줄 설명 + 오른쪽 보조 버튼 "AI 모델 관리/작업 이력/프로그램 정보") → 본문은 `QSplitter`로 좌우 분할. 왼쪽 카드에 "① 파일 ② 검사·보정 ③ 결과" 번호를 붙여 작업 순서를 보여 줌. 하단 `QStatusBar` |
| 분할 창 | `setChildrenCollapsible(False)`로 패널이 접혀 사라지지 않게 하고, 위치를 설정에 저장 |
| 모델 관리 창 | `ModelDialog` 표의 열: "사용(●) / 모델 / 역할 / 상태 / 메모리(올라감·-) / 크기 / 라이선스·상업 이용". 버튼: 이 모델 사용 · 설치/다시 설치 · 업데이트 확인 · 삭제(danger) · 메모리에서 내리기. **선택 상태(●)와 실제 로드 상태(메모리 열)를 따로 표시.** SHA-256 검증 안내 문구 |
| 툴팁 | 거의 모든 버튼에 한국어 툴팁. 단축키도 함께 적음 (예: "재생 / 일시정지 (Space)", "동영상 추가 (Ctrl+O)") |
| 창 저장·복원 | `QSettings(config/settings.ini, IniFormat)`로 geometry와 splitter 상태 저장. `ensure_on_screen()`(1046~1056행): 제목 표시줄 높이 40px 띠가 어느 모니터와 120px 이상 겹치지 않으면 주 모니터 가운데로 옮기고, 최소 800×560으로 크기 조정 |
| 작업표시줄 | `SetCurrentProcessExplicitAppUserModelID("Stacy.LipSyncAI")`, `assets/app.ico` |
| 이름·버전 | `version.py`가 단일 출처: `APP_NAME="Stacy LipSync AI"`, `APP_ID="StacyLipSyncAI"`, `VERSION="1.4"`, `AUTHOR="Stacy"`. 창 제목은 `f"{APP_NAME} {VERSION}"` |
| GUI 테스트 | `tests/test_v11.py`: `QT_QPA_PLATFORM=offscreen`으로 화면 없이 창을 만들어 "창이 화면 안으로 복원되는지", "작업 일시정지/재개/중지"를 시험. pytest-qt는 쓰지 않음(이 PC에도 설치되어 있지 않음) |

CLAUDE.md에 남은 GUI 선호 (`LipSync AI ...\CLAUDE.md` §9, §21, §25):
- "현대적이고 세련된 디자인, 일관된 스타일(테마), 직관적인 레이아웃"
- "버튼·컨트롤은 기능별로 그룹화하고 작업 흐름(파일 추가 → 검사 → 보정 → 확인)에 맞춰 배치"
- "일반 사용자도 이해하도록 전문 용어만 표시하지 말고 간단한 설명을 함께"
- "UI·안내·알림·오류·로그 등 사용자에게 보이는 모든 내용은 한국어"
- "진행률·현재 단계·처리 속도·남은 시간·오류를 GUI 안에 표시, 콘솔 창이 뜨지 않게"
- "일시 중지/재개와 중지를 구분"
- "라이선스가 비상업·연구용인 모델은 GUI와 문서에 명확히 표시"
- "기존 기능과 UI는 요청 없이 삭제·변경하지 않는다"

### 1.2 Stacy HEVC Studio — PowerShell + WPF (사용자가 "기준 창"으로 삼는 프로그램)

근거 파일: `FFmpeg StacyHEVCStudio 인코딩 (26.12.08 V1.3.2)\[26.12.08] FFMPEG 인코딩 프로그램 제작\src\StacyHEVCStudio.ps1` (9260줄), `ffmpeg-repo\CLAUDE.md` §5

- 창: `WindowStyle="None"` + `WindowChrome CaptionHeight="58"`로 직접 그린 제목 표시줄(최소화/최대화/닫기 버튼에도 툴팁). 1280×920, 최소 760×520 (2936~2943행)
- 바탕 `#0B0E1C`, 글자 `#E8EAF6`, 패널 `#141832`, 카드 `#191E3C`, 선 `#2A3160`, 보조 글자 `#A3ABD1`, 흐린 글자 `#6E77A3`, 입력칸 `#10142A`
- **강조 그라데이션 `#8B5CF6 → #EC4899 → #F97316`**(보라→분홍→주황). 헤더 배경도 그라데이션(`#1A1440 → #2A1452 → #3A1534`)
- **브랜드 표기 (3800행):** `<Run "Stacy "/><Run "HEVC" Foreground=AccentGrad/><Run " Studio"/>` 뒤에 작은 회색 버전 `1.3.x`. 즉 **"Stacy"는 흰색, 핵심 단어 하나만 그라데이션**
- 헤더 오른쪽에 "ffmpeg 확인 중..." **상태 칩**(빛나는 점 + 글자). 준비/경고 상태를 색 점으로 표시
- 스킨 기능(배경 이미지, 패널 투명도·어둡게·흐림), 기본값 이름 "Stacy 기본 다크 테마"
- 창 위치를 설정에 저장하고, 작업 영역(`WorkArea`)을 기준으로 화면 밖 보정 (`UiWorkAreasDip`, 6572행 근처)
- 로그 칸은 `Consolas, Malgun Gothic` 11.5
- CLAUDE.md §5: "직관적이고 일관된 UI, 진행률과 오류를 이해하기 쉽게, 설정 저장·복원, 파일·폴더 선택과 드래그 앤 드롭"

### 1.3 LHS SDH to SRT — PowerShell + WPF (HEVC Studio 디자인 복사)

근거 파일: `SDH 자막 to SRT 변환 프로그램 ...\SDH_to_SRT_v1.8\src\SdhToSrtStudio.ps1` 88~140행, `CLAUDE.md` §9.1, `수정 개선할 것\LHS SDH to SRT 수정 개선할 것.txt`

- 주석 "리소스: Stacy HEVC Studio 1.3.2 StacyHEVCStudio.ps1 에서 그대로 가져옴" → 팔레트, 버튼, 탭, 표 스타일이 HEVC Studio와 같음
- CLAUDE.md: "창 모양과 기능 배치는 Stacy HEVC Studio 프로그램 창과 비슷하게", "화면에 **최종 수정일과 시간** 표시", 버전 표기 `ver 1.4` 형식
- 사용자 개선 요청: "설정 탭 각 기능에 마우스를 올리면 추가 설명과 **실제 사용 예시**", "**툴팁이 화면 밖으로 잘리거나 다른 UI를 가리지 않게**", "창 크기·해상도가 바뀌어도 UI가 잘리거나 겹치지 않게", "로고에서 핵심 단어마다 색과 글꼴 스타일을 주되 조화롭게"

### 1.4 일관성 포인트 정리 [제안]

| 맞출 것 | 근거 | 새 프로그램 적용 |
|---|---|---|
| 이름 형식 `Stacy <이름>` | LipSync, HEVC | 예: `Stacy 음성인식 자동번역` 또는 `Stacy Speech Translator` (사용자 결정 필요). `version.py` 단일 출처 |
| 헤더 로고: "Stacy" 흰색 + 핵심 단어 강조색 + 작은 버전 | HEVC 3800행, LipSync 배지 | 헤더에 `Stacy` + **강조색 단어** + `v0.1` 배지 |
| 다크 기본 + 짙은 바탕 + 주황 계열 강조 | 세 프로그램 공통 | 다크 기본. 라이트는 추가로 제공 |
| 맑은 고딕 우선 | 세 프로그램 공통 | `'Malgun Gothic', 'Segoe UI Variable Text', 'Segoe UI'` |
| 헤더 상태 칩 | HEVC "ffmpeg 확인 중" | "ASR: large-v3 ● 로드됨 / 번역: NLLB ○ 미로드" 칩 |
| 번호 붙인 카드 ①②③ | LipSync | "① 파일 ② 설정 ③ 결과" |
| 모델 관리 창 열 구성 | LipSync `ModelDialog` | 같은 열 구성 + ASR/번역 탭 |
| 모든 버튼 툴팁 + 단축키 + 쉬운 설명 | 세 프로그램 + SDH 요청 | 툴팁 = "무엇을 하나 + 예시 + (단축키)" |
| 창 저장·복원 + 화면 밖 보정 | LipSync `ensure_on_screen` | 함수 그대로 재사용 |
| 최종 수정일시 표시 | SDH CLAUDE.md | "프로그램 정보" 창과 헤더 툴팁에 빌드 일시 |
| AppUserModelID, 전용 아이콘 | LipSync | `Stacy.<AppId>` |

참고: 사용자의 프로그램은 **LipSync(회색·주황)**와 **HEVC/SDH(남색·보라-분홍-주황 그라데이션)** 두 계열로 나뉩니다. 이번 프로그램은 PySide6이므로 코드 재사용이 쉬운 LipSync 계열을 기본으로 하고, 로고 강조에만 HEVC 그라데이션을 쓰는 절충안을 권합니다. **어느 계열로 할지는 사용자에게 확인할 항목입니다.** [제안]

---

## 2. 참고 사례별 장점과 가져올 패턴 (복제가 아니라 패턴만)

| 사례 | 확인한 사실 [자료] | 가져올 패턴 [제안] |
|---|---|---|
| **Subtitle Edit 5.x** | 번역 모드에서 구간 표에 "Original text" 열이 추가되고 편집기에 원문과 번역이 함께 나옴. 1:1로 맞지 않으면 "일치하는 원문만 보기 / 모든 원문 보기(짝 없는 줄은 흐리게)" 선택. 선택한 줄만 자동 번역(오른쪽 클릭). 번역 모드 켜고 끄기 단축키. 출처: https://github.com/SubtitleEdit/subtitleedit/blob/main/docs/features/main-window.md , https://subtitleedit.github.io/subtitleedit/features/auto-translate.html | **한 표에 # · 시작 · 끝 · 원문 · 번역 열** (같은 행이 곧 구간 연결). 선택 구간만 다시 번역. 짝 없는 구간은 흐리게. 원문 열 숨김/보임 단축키 |
| **Buzz** (MIT) | 작업 목록 메인 화면 + 가져오기 대화상자 + 별도 설정(모델 탭) + 두 번 누르면 열리는 전사 뷰어(검색, 재생, 속도). TXT/SRT/VTT 내보내기. "Resize"로 자막 길이 재분할. 출처: https://github.com/chidiwilliams/buzz , https://chidiwilliams.github.io/buzz/docs/usage/edit_and_resize | 파일 대기열 표 → 행 선택 시 결과 표시. 내보내기 형식 3종 동일. **자막 줄 길이 재분할**은 2차 기능 후보 |
| **MacWhisper** | 구간 편집, 찾아 바꾸기, 타임스탬프 조정, 글자 크기 변경, 재생 동기화, "**Show Translations Side By Side**" 토글. 무료판도 TXT/SRT/VTT. 출처: https://getwavenote.com/blog/macwhisper-review-2026 , https://www.macwhisper.com/ | **나란히 보기 토글**, 찾아 바꾸기(자주 틀리는 단어 일괄 수정), **글자 크기 조절**, 재생 위치와 구간 강조 동기화 |
| **Aiko** | "파일을 끌어다 놓으면 전사" 하나에 집중한 단순 흐름. 실시간 전사 같은 기능은 일부러 넣지 않음. 출처: https://weesperneonflow.ai/en/blog/2026-09-18-aiko-review-on-device-whisper-transcription-mac-2026/ | 첫 화면은 **빈 상태 안내("파일을 여기로 끌어다 놓으세요")** 하나만. 고급 설정은 숨김 |
| **DaVinci Resolve (Create Subtitles from Audio)** | 언어 Auto, 줄당 42자, 한 줄/두 줄, 간격 등 프리셋(Netflix 등). 다시 실행하면 직접 고친 내용을 덮어씀. 출처: https://www.makeuseof.com/davinci-resolve-how-to-create-auto-generated-subtitles/ , https://chatcut.io/blog/how-to-add-subtitles-in-davinci-resolve | 자막 줄 길이 프리셋. **"다시 실행 시 직접 고친 내용 덮어쓰기" 문제를 피한다**: 수정한 구간은 "수정됨" 표시를 하고, 재처리 전에 경고와 보존 선택지를 준다 |
| **DeepL 데스크톱** | 파일 번역: "Translate files" → 파일 선택·끌어 놓기 → 대상 언어 → 버튼. 여러 파일 일괄. 텍스트는 원문/번역 두 칸. 출처: https://support.deepl.com/hc/en-us/articles/360020569480-Translate-files-with-DeepL-file-translation | **버튼 글자에 대상 언어 넣기**("한국어로 번역 시작"). 원문 언어 ⇄ 대상 언어 맞바꾸기 버튼 |

---

## 3. GUI 프레임워크·위젯 라이브러리 비교와 추천

| 선택지 | 라이선스 [자료] | 최신 상태 [자료] | 장점 | 단점 | 판단 |
|---|---|---|---|---|---|
| **PySide6 + Fusion + 직접 쓴 QSS** | PySide6: LGPLv3 (동적 링크로 상용 배포 가능) | 6.12.1 설치됨 | 사용자의 LipSync와 같은 방식이라 QSS·창 복원·모델 관리 창 코드를 재사용. 다크/라이트를 토큰으로 완전 제어. Win10/11에서 모양 동일 | Win11 고유 질감(Mica, 애니메이션)은 직접 흉내 내야 함 | **추천** |
| PySide6 내장 `windows11` 스타일 | LGPLv3 | Qt 6.7에서 추가. Win11에서 기본. 다크/라이트 지원. XAML로 그림을 만들어 그림. 출처: https://wiki.qt.io/QtCS2024_Qt_on_Windows , https://forum.qt.io/topic/153241/qt-6-7-beta1-windows11-style-and-windeployqt | 코드 없이 Win11 모양 | **Win10에서 동작하지 않음**(플랫폼 플러그인). 항목 보기(표 등)가 팔레트를 잘 따르지 않는다는 보고(QTBUG-113169). QSS와 섞으면 결과가 어긋남(LipSync 911행 주석과 같은 이유). 배포 시 스타일 플러그인을 함께 넣어야 함 | 비추천(기본값으로는). 다만 Win11에서 "시스템 스타일" 선택지로는 가능 |
| PySide6-Fluent-Widgets (QFluentWidgets) | **비상업 GPLv3, 상업은 유료 라이선스**. PyPI 메타데이터에는 GPLv3만 표기. Pro 판은 별도 판매. 출처: https://pypi.org/project/PySide6-Fluent-Widgets/ , https://github.com/zhiyiYo/PyQt-Fluent-Widgets/tree/PySide6 | 1.11.3 (2026-08-01) | Fluent 모양의 완성된 위젯이 많음(내비게이션, 카드, 정보 막대) | GPLv3로 배포하면 **프로그램 전체 소스를 GPLv3로 공개할 의무**가 생길 수 있음. 판매나 기부 링크 등 상업 판단이 애매하면 유료 라이선스 필요. 가격 페이지(https://qfluentwidgets.com/price)는 JavaScript로만 보여 가격과 조건을 확인하지 못함. 지원하는 PySide6 버전 범위가 명시되어 있지 않아 6.12 호환은 **[미확인]**. PyQt5/6용 같은 이름 패키지와 함께 설치하면 충돌 | 비추천. 쓰려면 라이선스를 먼저 결정해야 함 |
| PyQtDarkTheme (qdarktheme) | MIT | 2.1.0 (2022-12-25)이 마지막. `Python >=3.7,<3.12` 출처: https://pypi.org/project/pyqtdarktheme/ | 한 줄로 다크/라이트 적용 | **이 PC의 Python 3.12.10에는 설치 불가**, 사실상 유지보수 중단 | 사용 불가 |
| Qt 6.8+ `QStyleHints.setColorScheme()` | LGPLv3 | Qt 6.8에서 추가. `colorScheme` 읽기는 6.5부터. 출처: https://doc.qt.io/qt-6/qstylehints.html | 시스템 다크/라이트 감지와 변경 알림(`colorSchemeChanged`) | windowsvista(Win10 기본)는 다크를 못 그려서 다른 프로젝트들도 Win10 다크에서는 Fusion으로 바꿈. 출처: https://github.com/86Box/86Box/pull/9045 , https://github.com/PlotPyStack/guidata/pull/140 | **추천 방식의 보조로 사용**: "시스템 따라가기" 감지에만 씀 |

**추천 구성 [제안]**
- `QApplication.setStyle("Fusion")` 고정. `theme.py` 하나에 색 토큰 사전 두 개(dark/light)를 두고, QSS 문자열 템플릿 하나에 넣어 적용합니다. LipSync `STYLE`의 색 값을 토큰 이름으로 바꾸기만 하면 됩니다.
- 테마 선택지: "시스템 따라가기 / 다크 / 라이트". 시스템 감지는 `QGuiApplication.styleHints().colorScheme()`과 `colorSchemeChanged` 신호를 씁니다.
- 아이콘: 이모지(🔊 등)는 Win10과 Win11에서 다르게 보이므로 **Segoe Fluent Icons(Win11) / Segoe MDL2 Assets(Win10)** 글꼴 문자나 SVG를 씁니다. **[추정]** 다크/라이트 전환 때 색을 바꾸려면 SVG를 칠하는 쪽이 간단합니다.

---

## 4. 화면 구성안 (텍스트 와이어프레임) [제안]

### 4.1 메인 화면 (기본 1280×820, 최소 960×600)

```
┌──────────────────────────────────────────────────────────────────────────────────────┐
│ [아이콘] Stacy 음성인식 자동번역 [v0.1]  오디오·영상의 말을 글로 옮기고 번역합니다        │
│        ASR ● large-v3 (GPU, 로드됨)   번역 ○ NLLB-600M (선택됨·미로드)                 │
│                                 [AI 모델 관리] [설정] [작업 이력] [프로그램 정보] [☀/☾] │
├──────────────────────┬───────────────────────────────────────────────┬───────────────┤
│ ① 파일 대기열         │ ③ 결과: interview_01.mp4                      │ 선택 구간 편집 │
│ [+ 파일 추가][비우기]  │ 보기:[나란히▼] [불확실만 □] 찾기[________][⇄]  │ #12           │
│ ┌──────────────────┐ │ ┌──┬────────────┬──────────────┬─────────────┐│ 00:01:12.340  │
│ │ 이름      상태  % │ │ │# │ 시간        │ 원문 (영어)    │ 번역 (한국어) ││ → 00:01:15.020│
│ │ a.mp4  ✔ 완료 100│ │ ├──┼────────────┼──────────────┼─────────────┤│ [−0.1s][+0.1s]│
│ │ b.wav  ▶ 전사  42│ │ │11│00:01:08.1  │ So we decided│ 그래서 우리는 ││ 원문:          │
│ │ c.m4a  … 대기    │ │ │12│00:01:12.3 ⚠│ the, uh, plan│ 그 계획은...  ││ [여러 줄 편집] │
│ │ d.mp3  ✖ 오류    │ │ │13│00:01:15.0 ✎│ Next week... │ 다음 주에...  ││ 번역:          │
│ └──────────────────┘ │ └──┴────────────┴──────────────┴─────────────┘│ [여러 줄 편집] │
│  여기로 파일을 끌어다   │ ⚠ = 인식 불확실(노란 띠)  ✎ = 직접 수정함        │ 신뢰도 0.42 ⚠  │
│  놓아도 됩니다          │ [▶ 구간 재생] [이 구간 다시 번역] [다음 불확실 F8]│ [되돌리기]     │
│ ② 처리 설정           │                                               │               │
│ 입력 언어 [자동 감지▼] │                                               │               │
│ 번역 언어 [한국어  ▼]  │                                               │               │
│ [ 전사 + 번역 시작 ]   │ 저장: [SRT][VTT][TXT] [원문/번역/둘 다▼] [저장 폴더 열기]       │
├──────────────────────┴───────────────────────────────────────────────┴───────────────┤
│ 진행: b.wav  [██████████░░░░░░░░] 42%  단계: 2/3 음성 인식   속도 6.3배속   남은 약 3분 │
│ 전체 2/4 파일   [⏸ 일시정지] [■ 중지] [↻ 실패한 파일 다시]          [로그 ▾ 펼치기]     │
├──────────────────────────────────────────────────────────────────────────────────────┤
│ (펼친 로그) 07:31:02 [정보] large-v3 로드 완료 (GPU) / 07:31:40 [오류] d.mp3: 소리가 없음  │
│            → 원인과 해결 방법 한 줄 + [자세히] [로그 파일 열기] [복사]                   │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

설계 근거와 세부 [제안]
- 가운데 표 한 행 = 한 구간. 원문과 번역이 같은 행에 있으므로 **구간 연결이 구조로 보장**됩니다(Subtitle Edit 방식). 보기 선택: 나란히 / 원문만 / 번역만.
- 표는 읽기 전용, 수정은 오른쪽 편집기에서 합니다. 표 칸을 두 번 눌러도 수정할 수 있게 합니다(LipSync 구간 표와 같은 방식).
- 불확실 구간: 시간 칸에 ⚠, 행 왼쪽에 노란 띠(`#F2C94C`, LipSync와 같은 색), 툴팁에 "인식 신뢰도가 낮습니다. 재생해서 확인하세요. (근거: 평균 확률 0.42)". 색만으로 구분하지 않고 기호도 함께 씁니다(접근성).
- 직접 수정한 구간은 ✎로 표시합니다. 다시 처리할 때 "수정한 구간 12개를 유지할까요?"라고 묻습니다(Resolve의 덮어쓰기 문제를 피함).
- 진행 막대 줄: 현재 파일, 단계(1 음성 추출 → 2 음성 인식 → 3 번역 → 4 저장), 처리 속도(재생 시간 대비 배속), 남은 시간, 전체 파일 수. 시작 직후 남은 시간은 "계산 중"으로 표시합니다.
- 일시정지와 중지를 구분하고, 실패한 파일만 다시 처리합니다(LipSync §9, §26과 같음).
- 오류는 "무엇이 / 왜 / 어떻게 고치나" 세 가지를 한국어로 보여 주고, 원문 영어 오류는 [자세히] 안에 둡니다.
- 1280px보다 좁으면 오른쪽 편집기가 표 아래로 내려갑니다(또는 분할 창을 접을 수 없게 하고 최소 폭을 지정).
- 미디어 재생(QtMultimedia)은 1차 범위에서 "구간 재생" 버튼 정도만 넣습니다. 파형은 2차 후보입니다.

### 4.2 AI 모델 관리 창 (대화상자 1000×560)

```
┌ AI 모델 관리 - Stacy 음성인식 자동번역 ─────────────────────────────────────────────┐
│ [음성 인식(ASR)] [번역]                                   저장 위치: D:\...\models [변경] │
│ ┌────┬───────────────┬──────────┬─────────┬──────────┬───────┬────────────────────┐ │
│ │사용│ 모델           │ 언어      │ 상태     │ 메모리    │ 크기   │ 라이선스 / 상업 이용 │ │
│ ├────┼───────────────┼──────────┼─────────┼──────────┼───────┼────────────────────┤ │
│ │ ●  │ large-v3-turbo │ 다국어 99 │ ✔ 설치됨 │ ● 올라감 GPU│ 1.6GB │ MIT / 가능          │ │
│ │    │ medium         │ 다국어    │ ✔ 설치됨 │ -        │ 1.5GB │ MIT / 가능          │ │
│ │    │ (예시 모델)     │ 영어      │ ↓ 받는 중 37% 12MB/s 남은 2분 │     │ CC-BY-NC / ⚠ 불가 │ │
│ └────┴───────────────┴──────────┴─────────┴──────────┴───────┴────────────────────┘ │
│ 선택한 모델 설명: 정확도 ★★★★ 속도 ★★★ 권장 VRAM 6GB. 출처 URL. SHA-256 확인 완료.          │
│ [이 모델 사용] [받기/다시 받기] [받기 취소] [업데이트 확인] [메모리에 올리기] [메모리에서 내리기] [삭제] │
│ 상태: "사용(●)"은 다음 작업에 쓸 모델, "메모리(올라감)"는 지금 실제로 불러온 모델입니다.   [닫기] │
└──────────────────────────────────────────────────────────────────────────────────┘
```
- **선택 상태(사용 ●)와 실제 로드 상태(메모리 열)를 다른 열로 분리**하고, 헤더 상태 칩에도 "선택됨·미로드 ○ / 로드됨 ●"으로 함께 보여 줍니다.
- 비상업 모델은 ⚠와 주황 글자로 표시합니다(LipSync CLAUDE.md 요구).
- 받는 중에는 그 행에 진행률을 보여 주고, 취소할 수 있게 합니다. 작업 중이면 삭제와 내리기를 막고 툴팁으로 이유를 설명합니다.

### 4.3 설정 창 (대화상자 760×560, 왼쪽 목록 + 오른쪽 내용)

```
┌ 설정 ──────────────────────────────────────────────────────────────┐
│ ┌──────────┐  화면                                                    │
│ │ 화면      │  테마        (●) 시스템 따라가기 ( ) 다크 ( ) 라이트          │
│ │ 처리      │  글자 크기   [ 100% ▼ ]  (90/100/115/130%)  ⓘ              │
│ │ 자막 저장  │  미리보기:   가나다 ABC 00:01:12.340                         │
│ │ 저장 위치  │                                                          │
│ │ 고급·로그  │  처리                                                    │
│ └──────────┘  장치 [자동(GPU 우선)▼]  불확실 기준 [0.60]  ⓘ 예: 0.6 미만이면 ⚠ │
│               자막 저장: 줄당 최대 [42]자, 최대 [2]줄, 인코딩 UTF-8(BOM 없음/있음) │
│               기본 형식 [SRT▼]  파일 이름 규칙 [{이름}.{언어}.srt]             │
│                                             [기본값으로] [취소] [저장]      │
└──────────────────────────────────────────────────────────────────────┘
```
- ⓘ에 마우스를 올리면 "무엇을 하나 + 실제 예시"를 보여 줍니다(SDH 개선 요청 §4).

---

## 5. 작업 흐름 [제안]

1. **처음 실행:** 설치된 모델이 없으면 메인 화면 가운데에 "먼저 음성 인식 모델을 받아야 합니다 [모델 관리 열기]" 안내 카드를 보여 줍니다(이때 시작 버튼은 꺼 두고, 툴팁에 이유를 적음).
2. **파일 추가:** 끌어다 놓기, Ctrl+O, 폴더 추가. 지원하지 않는 형식은 대기열에 "✖ 지원하지 않는 형식"으로 남기고 이유를 툴팁에 적습니다. 같은 파일이 두 번 들어오면 건너뛰고 알려 줍니다.
3. **설정:** 입력 언어(자동 감지 / 직접 선택), 번역 언어, "전사만 / 전사 + 번역".
4. **시작:** 모델이 메모리에 없으면 먼저 "모델 불러오는 중" 단계를 보여 줍니다. 파일마다 음성 추출 → 인식 → 번역 → 자동 저장 순서로 처리합니다. 실행 중에는 설정을 바꿀 수 없게 막습니다.
5. **검토:** 행을 선택하면 결과가 나타나고, 감지된 언어는 "감지: 영어(97%)"처럼 보여 줍니다. F8로 다음 불확실 구간으로 갑니다. 수정, 구간 재생, 이 구간만 다시 번역을 할 수 있습니다.
6. **저장:** SRT / VTT / TXT 중 무엇을 저장할지(원문 / 번역 / 둘 다 / 두 언어 한 파일), 그리고 덮어쓰기 확인을 고릅니다. 원본 미디어는 절대 건드리지 않습니다.
7. **실패 처리:** 실패한 파일만 다시 처리합니다. 로그는 파일로 저장하고 [로그 파일 열기]를 제공합니다.
8. **종료:** 작업 중이면 확인을 받습니다. 저장하지 않은 수정이 있으면 경고합니다. 창 위치, 분할 창, 테마, 언어 선택을 저장합니다.

단축키 초안: Ctrl+O 추가, Ctrl+Enter 시작, Esc 중지 확인, Space 구간 재생, F8/Shift+F8 다음·이전 불확실, Ctrl+S 저장, Ctrl+F 찾기, Ctrl+H 바꾸기, Ctrl+Z/Y 되돌리기·다시, Ctrl+Plus/Minus 글자 크기.

---

## 6. 색상·글꼴·간격 토큰 제안

### 6.1 색 토큰 [제안]. 다크는 LipSync 값을 그대로 이어받음 [자료]

| 토큰 | 다크 (LipSync 값) | 라이트 (새 제안) | 용도 |
|---|---|---|---|
| `bg` | `#14161C` | `#F5F6F8` | 창 바탕 |
| `surface` | `#1B1E27` | `#FFFFFF` | 헤더, 카드 |
| `surface_alt` | `#1F222B` | `#EEF0F3` | 표 머리, 탭 |
| `input` | `#101218` | `#FFFFFF` | 입력칸, 로그 |
| `line` | `#2A2E3A` | `#D5D8DE` | 테두리 |
| `line_strong` | `#353A49` | `#B9BEC8` | 버튼 테두리 |
| `text` | `#E6E8EE` | `#1A1C22` | 본문 |
| `text_sub` | `#8D93A5` | `#5B6170` | 보조 설명 |
| `text_disabled` | `#6B7080` | `#9AA0AC` | 꺼진 컨트롤 (대비 의무 예외) |
| `accent` | `#FF7A45` | `#C2410C` | 주 버튼, 진행 막대, 선택 테두리 |
| `on_accent` | `#14161C` | `#FFFFFF` | 주 버튼 글자 |
| `accent_hover` | `#FF8F63` | `#9A3412` | |
| `selection` | `#3A2F2A` | `#FFE4D6` | 선택 행 |
| `ok` | `#4CD964` | `#15803D` | 완료, 설치됨 |
| `warn` | `#F2C94C` | `#A16207` | 불확실, 주의 |
| `error` | `#FF8A80` | `#B91C1C` | 오류 |
| `brand_grad` | `#8B5CF6→#EC4899→#F97316` | 같음 | 로고 핵심 단어만 (HEVC 계열) |

대비 계산값 (WCAG 상대 휘도 공식으로 직접 계산 [자료 기준: https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html — 본문 4.5:1, 큰 글자 3:1, UI 요소 3:1]):
- 다크 `text_sub #8D93A5` / `surface #1B1E27` ≈ **5.4:1** 통과
- 다크 `on_accent #14161C` / `accent #FF7A45` ≈ **7.0:1** 통과
- 라이트에서 흰 글자 / `#FF7A45` ≈ **2.6:1** 실패. 그래서 라이트 강조색은 `#C2410C`(흰 글자와 ≈ **5.2:1** 통과)로 바꿉니다.
- 라이트의 나머지 값은 구현할 때 자동 검사로 확인합니다(§8.3).

### 6.2 글꼴 [자료: https://learn.microsoft.com/en-us/windows/apps/design/signature-experiences/typography ]
- Win11 시스템 글꼴은 Segoe UI Variable입니다. 한국어 UI 글꼴로는 Microsoft가 **Malgun Gothic**을 권장합니다. 최소 크기는 12px Regular / 14px Semibold, 강조는 Bold 대신 Semibold를 쓰고 기울임은 쓰지 않습니다.
- 타입 램프(epx): Caption 12/16, Body 14/20, Body Strong 14/20 Semibold, Body Large 18/24, Subtitle 20/28, Title 28/36.
- [제안] `font-family: 'Malgun Gothic', 'Segoe UI Variable Text', 'Segoe UI'`(사용자 기존 순서 유지). Win10에는 Segoe UI Variable이 없지만 목록의 다음 글꼴로 넘어가므로 문제없습니다. 크기: 본문 13px(LipSync와 같음)을 기본으로 하되, 자막 표와 편집기는 14px로 하고 설정의 "글자 크기"(90~130%)로 조절합니다. 제목 20px Semibold, 카드 제목 14px Semibold, 보조 12px. 타임스탬프와 로그는 `Consolas`(숫자 폭이 같아 열이 맞음).

### 6.3 간격·모양 [자료: https://learn.microsoft.com/en-us/windows/apps/design/basics/content-basics , https://learn.microsoft.com/en-us/windows/apps/design/signature-experiences/geometry ]
- Fluent: 버튼 사이 8, 컨트롤과 머리글 사이 8, 컨트롤과 라벨 사이 12, 영역 사이 12, 바깥 가장자리 16 (모두 4의 배수). 둥근 모서리는 컨트롤 4px, 창·대화상자·팝업 8px, 툴팁 4px.
- [제안] 간격 토큰 `4 / 8 / 12 / 16 / 24`. 모서리는 LipSync 값(카드 12, 버튼 8, 입력 6)을 유지해 기존 프로그램과 통일합니다. Fluent보다 조금 둥글지만 사용자 스타일을 우선합니다. 컨트롤 높이는 32px(Fluent 기본), 표 행 높이는 28~32px입니다.

---

## 7. Win10/11 · 고DPI · 다중 모니터 대응

### 7.1 Win10/11 차이 [자료+제안]
- Mica는 Windows 빌드 22000(Win11) 이상에서만 동작합니다. 그 아래에서는 단색으로 대체되고, 투명 효과를 끄거나 절전 모드일 때도 단색이 됩니다. 출처: https://learn.microsoft.com/en-us/windows/apps/design/style/mica
- [제안] **Mica는 쓰지 않습니다.** Qt 위젯에 Mica를 적용하려면 DWM API 호출과 투명 배경 처리가 필요해 위험이 크고 효과는 적습니다. 대신 단색 `bg`/`surface` 두 층으로 같은 계층감을 냅니다(Microsoft의 단색 대체 방식과 같음).
- Fusion + QSS를 쓰므로 Win10과 Win11의 모양 차이는 창 테두리(Win11은 둥근 모서리)뿐입니다.
- [제안] 제목 표시줄은 **기본 Windows 제목 표시줄을 유지**합니다(HEVC처럼 직접 그리지 않음). 스냅 레이아웃, 접근성, 다중 모니터 동작을 공짜로 얻기 때문입니다. 다크 모드 제목 표시줄은 Qt 6.5+에서 시스템 색 구성표를 따릅니다 **[추정: 실기 확인 필요]**.
- 시스템 다크/라이트 감지: `styleHints().colorScheme()`(6.5+), 변경 알림 `colorSchemeChanged`. Win10의 windowsvista 스타일은 다크를 못 그리지만 우리는 Fusion을 쓰므로 해당 없음.
- 이모지 아이콘은 Win10/11에서 모양이 다르므로 쓰지 않습니다(§3).

### 7.2 고DPI [자료: https://doc.qt.io/qt-6/highdpi.html ]
- Qt 6는 기본으로 **Per-Monitor DPI Aware V2**이고, 배율 반올림 정책 기본값은 PassThrough(125%, 150%, 175%를 그대로 사용)입니다. 앱 코드는 논리 픽셀로 작성합니다.
- QSS의 px 값은 논리 픽셀이라 자동으로 확대됩니다. 단, `QPainter`로 직접 그리는 부분(파형, 신뢰도 막대)은 `devicePixelRatio`를 고려해야 합니다.
- 시험할 때는 `QT_SCALE_FACTOR=1.5`처럼 환경 변수로 전체 배율을 바꿀 수 있습니다(시스템 배율에 곱해짐).
- [제안] 아이콘은 SVG나 글꼴 문자로 넣습니다(비트맵이 흐려지지 않음). `setFixedWidth` 같은 고정 크기는 최소한만 쓰고 레이아웃에 맡깁니다. 125%, 150%, 175%에서 글자가 잘리지 않는지 화면 캡처로 확인합니다.

### 7.3 다중 모니터·창 위치 [자료+제안]
- Qt 문서: Windows는 화면을 물리 픽셀로 배치하므로, 배율이 다른 모니터 사이에 논리 좌표상 빈틈("섬")이 생길 수 있습니다. "한 화면의 바로 바깥이 다음 화면"이라고 가정하지 말고 `QGuiApplication.screens()`로 판단해야 합니다.
- [제안] LipSync의 `ensure_on_screen()`을 그대로 재사용합니다. 제목 표시줄 띠가 어느 화면의 `availableGeometry()`(작업 표시줄 제외)와 120px 이상 겹치지 않으면 주 모니터 가운데로 옮기고 크기를 줄입니다. 추가로 할 일:
  - 시작할 때뿐 아니라 `QGuiApplication.screenRemoved` 신호가 오면 다시 검사합니다(실행 중에 모니터를 뽑는 경우).
  - 최대화 상태는 `saveGeometry()`에 포함되므로 그대로 둡니다.
  - 대화상자(모델 관리, 설정)도 위치를 저장하고 같은 검사를 거칩니다.
  - 툴팁이 화면 밖으로 잘리지 않게 긴 툴팁은 줄바꿈 폭을 제한합니다(약 40자, `<p style='white-space:pre-wrap'>` 또는 HTML 폭 지정). Qt 툴팁은 기본적으로 화면 안으로 위치를 보정하지만, 긴 한 줄 툴팁은 보기 나쁩니다(SDH 개선 요청).

---

## 8. 품질검증 계획

### 8.1 기능별 테스트 체크리스트 [제안]

| 영역 | 확인 항목 | 자동화 |
|---|---|---|
| 파일 추가 | 끌어다 놓기(파일 여러 개, 폴더), Ctrl+O, 한글·공백·특수문자·긴 경로, 중복 무시, 지원하지 않는 형식 안내, 0바이트·손상 파일 | ○ (드롭은 `QMimeData`로 흉내 냄) |
| 대기열 | 순서, 상태 표시(대기/진행/완료/오류/취소), 진행 중 추가, 삭제 막기 | ○ |
| 언어 | 자동 감지 결과 표시, 직접 선택 시 그대로 전달, 원문 언어와 번역 언어가 같을 때 경고 | ○ (모델은 가짜로 대체) |
| 모델 관리 | 선택(●)과 로드(메모리) 상태가 따로 바뀌는지, 받기 진행·취소·이어받기, SHA-256 불일치 시 사용 거부, 작업 중 삭제 막기, 비상업 라이선스 표시 | ○ 표시·상태 / △ 실제 다운로드는 수동 |
| 처리 | 단계 표시 순서, 진행률이 줄어들지 않음, 속도·남은 시간 표시, 일시정지/재개/중지, 실패만 다시, 중지 후 임시 파일 정리 | ○ (가짜 작업자) |
| 결과 표 | 원문·번역 행 정렬, 불확실 ⚠ 표시 기준값, 수정 ✎ 표시, 되돌리기, 찾아 바꾸기, F8 이동 | ○ |
| 저장 | SRT 번호·`,` 밀리초·빈 줄, VTT `WEBVTT` 머리글·`.` 밀리초, TXT, UTF-8, 덮어쓰기 확인, 원본 보존, 저장 후 다시 읽어서 비교(왕복 시험) | ○ |
| 오류·로그 | 한국어 메시지 + 원인 + 해결, 로그 파일 생성, 복사, GPU 메모리 부족 시 CPU로 전환 안내 | ○ / △ |
| 툴팁 | **모든 버튼·입력에 툴팁이 비어 있지 않은지** 일괄 검사 | ○ (`findChildren`로 순회) |
| 테마 | 다크/라이트/시스템 전환, 재시작 후 유지, 대비 기준 통과 | ○ (토큰 대비 계산) / △ 눈으로 확인 |
| DPI | 100/125/150/175/200%에서 잘림 없음 | △ (`QT_SCALE_FACTOR`로 캡처 비교) |
| 창 | 크기·위치·분할 창 복원, 화면 밖 좌표 보정, 모니터 제거 시 보정, 최소 크기에서 겹침 없음 | ○ (LipSync `test_window_restored_on_screen` 방식) / △ 실제 모니터 탈착은 수동 |
| 키보드 | Tab 순서가 화면 순서와 같음, 모든 기능을 마우스 없이 사용 가능, 단축키 충돌 없음, 포커스 테두리가 보임 | △ |
| 접근성 | 색만으로 상태를 구분하지 않음(⚠✎✔ 기호 병행), `setAccessibleName` 설정, 글자 크기 130%에서 배치 유지, 고대비 모드 | △ |
| 장시간 | 1~2시간 파일, 파일 20개 연속 처리, 메모리 증가 없음, UI가 멈추지 않음(작업은 QThread) | △ |

○ = 자동 시험 가능, △ = 일부 자동·실기 확인 필요

### 8.2 회귀 테스트 [제안]
- 버전마다 `tests/test_v0_x.py`를 추가하는 LipSync 방식을 따르고, 이전 시험은 지우지 않습니다.
- 짧은 고정 샘플(예: 한국어·영어·일본어 각 10~20초, 무음, 음악만 있는 파일)과 기대 결과(SRT)를 저장해 두고, 형식과 시간 순서만 엄격하게 비교합니다. 인식 문장 자체는 모델마다 다르므로 비교하지 않거나 유사도 기준으로 봅니다.
- 화면 회귀: 주요 화면(메인, 모델 관리, 설정 × 다크/라이트 × 100/150%)을 `QWidget.grab()`으로 PNG 저장해 작업기록 폴더에 남기고, 이전 버전과 눈으로 비교합니다. 픽셀 단위 자동 비교는 글꼴 렌더링 차이로 깨지기 쉬워 권하지 않습니다.
- 시험하지 않은 기능은 "완료"로 보고하지 않습니다(사용자 공통 규칙).

### 8.3 자동화 [자료+제안]
- **pytest-qt 4.5.0** (MIT, 2025-07-01, PySide6 지원): `qtbot`(클릭·키 입력 흉내), `waitSignal`(신호 기다리기), Qt 경고 메시지 수집, 슬롯 안의 예외를 시험 실패로 처리. 출처: https://pypi.org/project/pytest-qt/ — **이 PC에는 설치되어 있지 않으므로 설치는 승인 후에 합니다.** 설치하지 않을 경우 LipSync처럼 `QT_QPA_PLATFORM=offscreen` + `QApplication` 직접 생성 방식으로도 대부분 가능합니다.
- 화면 없이 실행: `QT_QPA_PLATFORM=offscreen`. 단, offscreen에서는 시스템 색 구성표, 실제 DPI, 드래그 앤 드롭 OS 처리가 실제와 다릅니다(guidata PR #140에서도 offscreen은 색 구성표를 적용하지 않는다고 언급).
- 무거운 모델 대신 가짜 엔진(정해진 구간과 신뢰도를 돌려주는 클래스)을 GUI에 넣어 처리 흐름, 진행률, 취소를 빠르게 시험합니다.
- 자동 검사 스크립트 후보: (1) 툴팁 누락 검사 (2) 색 토큰 대비 계산(4.5:1 / 3:1) (3) SRT/VTT 형식 검사와 왕복 시험 (4) 창 복원·화면 밖 보정 (5) 모든 화면 캡처 생성.

### 8.4 Win10 실기 시험이 불가능할 때 한계 표시 방법 [제안]
- 이 PC는 Windows 11 Pro 26200입니다. Win10 실기기가 없으면 다음을 대신 하고, **보고서와 README에 "Win10: 실기 미검증" 항목을 따로 표로 남깁니다.**
  - 대체 시험: Fusion 스타일이라 모양이 OS와 거의 무관하다는 점, `QT_STYLE_OVERRIDE=windowsvista`로 Win10 기본 스타일을 흉내 낸 실행(86Box PR이 쓴 방법), Segoe UI Variable을 빼고 Segoe UI 글꼴만으로 화면 캡처, Mica를 쓰지 않음.
  - 검증 못 하는 것: 실제 Win10 글꼴 렌더링, DWM 제목 표시줄 다크 모드, Win10 고DPI 드라이버 조합, Win10의 GPU 드라이버·CUDA 동작, 설치 프로그램 동작.
  - 표시 형식 예:

| 항목 | Win11 실기 | Win10 | 근거 |
|---|---|---|---|
| 메인 화면 표시 | ✔ 확인(캡처) | ⚠ 미검증 · 흉내 실행만 | QT_STYLE_OVERRIDE=windowsvista 캡처 |
| 다크 제목 표시줄 | ✔ | ✖ 미검증 | Win10 실기 없음 |

- 가능하면 Windows 10 가상 머신(Hyper-V)에서 Portable 판을 실행하는 시험을 별도 작업으로 제안합니다(설치와 다운로드가 필요하므로 사용자 승인 대상).

---

## 9. 사용자에게 확인할 항목

1. 프로그램 정식 이름(`Stacy ...`)과 앱 ID
2. 색 계열: LipSync(회색·주황) 또는 HEVC/SDH(남색·그라데이션)
3. 배포 형태와 상업 이용 여부 → QFluentWidgets 사용 가능성과 모델 라이선스 표시 수준
4. pytest-qt 설치 승인 여부
5. 미디어 재생과 파형을 1차 범위에 넣을지

## 10. 출처 목록

- Microsoft 타이포그래피: https://learn.microsoft.com/en-us/windows/apps/design/signature-experiences/typography
- Microsoft 간격: https://learn.microsoft.com/en-us/windows/apps/design/basics/content-basics
- Microsoft 기하(모서리): https://learn.microsoft.com/en-us/windows/apps/design/signature-experiences/geometry
- Microsoft Mica: https://learn.microsoft.com/en-us/windows/apps/design/style/mica
- Qt High DPI: https://doc.qt.io/qt-6/highdpi.html
- QStyleHints: https://doc.qt.io/qt-6/qstylehints.html
- Qt windows11 스타일: https://wiki.qt.io/QtCS2024_Qt_on_Windows , https://forum.qt.io/topic/153241/qt-6-7-beta1-windows11-style-and-windeployqt , https://forum.qt.io/topic/153499/fusion-and-windows11-style-currently-broken-in-qt-6-7beta1
- Win10 대체 사례: https://github.com/86Box/86Box/pull/9045 , https://github.com/PlotPyStack/guidata/pull/140
- QFluentWidgets: https://pypi.org/project/PySide6-Fluent-Widgets/ , https://github.com/zhiyiYo/PyQt-Fluent-Widgets/tree/PySide6 , https://qfluentwidgets.com/price (내용 확인 실패)
- PyQtDarkTheme: https://pypi.org/project/pyqtdarktheme/
- pytest-qt: https://pypi.org/project/pytest-qt/
- WCAG 대비: https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html
- Subtitle Edit: https://github.com/SubtitleEdit/subtitleedit/blob/main/docs/features/main-window.md , https://subtitleedit.github.io/subtitleedit/features/auto-translate.html
- Buzz: https://github.com/chidiwilliams/buzz , https://chidiwilliams.github.io/buzz/docs/usage/edit_and_resize
- MacWhisper: https://www.macwhisper.com/ , https://getwavenote.com/blog/macwhisper-review-2026
- Aiko: https://weesperneonflow.ai/en/blog/2026-09-18-aiko-review-on-device-whisper-transcription-mac-2026/
- DaVinci Resolve: https://www.makeuseof.com/davinci-resolve-how-to-create-auto-generated-subtitles/ , https://chatcut.io/blog/how-to-add-subtitles-in-davinci-resolve
- DeepL: https://support.deepl.com/hc/en-us/articles/360020569480-Translate-files-with-DeepL-file-translation

## 11. 확인하지 못한 것 (한계)

- QFluentWidgets 상업 라이선스 가격·조건(가격 페이지가 JavaScript 전용이라 읽지 못함)과 PySide6 6.12 호환 여부
- Buzz가 쓰는 GUI 프레임워크(README에 명시 없음. PyQt 계열로 알려져 있으나 이번에 확인하지 못함)
- DaVinci Resolve·DeepL·MacWhisper 화면은 직접 실행하지 않고 문서와 리뷰로만 확인함
- 라이트 테마 색은 일부만 대비를 계산함. 나머지는 구현할 때 자동 검사로 확인 필요
- Win10 실기 시험 불가(§8.4)
