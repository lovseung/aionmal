"""버전과 이름의 단일 출처. 수정·테스트가 끝날 때마다 VERSION의 맨 뒤를 1 올리고(9 다음은 앞자리: 1.3.9 → 1.4.0) CHANGELOG.md에 기록한다."""
APP_NAME = "HoDol Onmal AI"
DIST_ID = "HoDol_Onmal_AI"       # 배포 파일·실행 파일·데이터 폴더 이름
VERSION = "1.3.3"
EXE = f"{DIST_ID}_v{VERSION}.exe"
# 예전 번호 방식(1.3.3 → 1.33). 1.29~1.32 는 1.3.3 을 1.32 보다 낮게 보므로 업데이트 정보(onmal_update.json)와 '켜졌음' 표시에는 계속 이 번호를 쓴다
OLD_VERSION = "".join(VERSION.rsplit(".", 1))
AUTHOR = "HoDol"
RELEASE_DATE = "2026-12-28"     # 제작 날짜: 버전을 올릴 때 함께 바꾼다
