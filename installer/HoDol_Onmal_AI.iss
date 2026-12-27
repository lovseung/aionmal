; HoDol Onmal AI 설치 프로그램 (Inno Setup). build.py가 /DAppVer, /DSrcDir 를 넘긴다. 내용물은 Portable과 동일.
#ifndef AppVer
  #define AppVer "1.0"
#endif
#define AppName "HoDol Onmal AI"
#define AppExe "HoDol_Onmal_AI_v" + AppVer + ".exe"
[Setup]
AppId={{244C8071-7E5B-463C-B350-AD8022F47A7B}
AppName={#AppName}
AppVersion={#AppVer}
AppPublisher=HoDol
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
AllowNoIcons=yes
; 설치 경로 지정 페이지, 시작 메뉴 그룹 페이지 제공 (기본값 유지)
OutputDir=..\dist\Setup
OutputBaseFilename=HoDol_Onmal_AI_Setup_v{#AppVer}
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
Compression=lzma2/fast
SolidCompression=no
DiskSpanning=yes
DiskSliceSize=2000000000
WizardStyle=modern
SetupIconFile={#IconFile}
UninstallDisplayIcon={app}\onmal\assets\app.ico
UninstallDisplayName={#AppName}
SetupLogging=yes

[Languages]
Name: "korean"; MessagesFile: "compiler:Languages\Korean.isl"

[Tasks]
Name: "desktopicon"; Description: "바탕 화면에 바로가기 만들기"; GroupDescription: "추가 작업:"

[Files]
; 프로그램 파일. 실행 시험 중 Portable 폴더에 생긴 캐시·로그·설정은 넣지 않는다
Source: "{#SrcDir}\*"; DestDir: "{app}"; Excludes: "\models\*,\cache\*,\logs\*,\config\*,\output\*,\_update\*,\_backup\*,__pycache__"; Flags: recursesubdirs createallsubdirs ignoreversion
; AI 모델 4개(약 12.6GB, 사용자 결정 2026-12-14: 설치 직후 인터넷 없이 동작). 이미 압축된 형식이라 다시 압축하지 않는다(빌드 시간 절약).
; 프로그램 안 업데이트가 만드는 보관·임시 폴더는 넣지 않는다
Source: "{#SrcDir}\models\*"; DestDir: "{app}\models"; Excludes: "\_backup\*,\_staging\*"; Flags: recursesubdirs createallsubdirs ignoreversion nocompression

[InstallDelete]
; 옛 이름(1.29 까지)의 바로 가기
Type: files; Name: "{group}\Stacy Onmal AI.lnk"
Type: files; Name: "{group}\Stacy Onmal AI 제거.lnk"
Type: files; Name: "{autodesktop}\Stacy Onmal AI.lnk"
; 이전 버전의 실행 파일(이름에 버전이 들어가 덮어써지지 않는다)
Type: files; Name: "{app}\StacyOnmalAI.exe"
Type: files; Name: "{app}\HoDol_Onmal_AI_v*.exe"

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; IconFilename: "{app}\onmal\assets\app.ico"
Name: "{group}\{#AppName} 제거"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; IconFilename: "{app}\onmal\assets\app.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\runtime\python.exe"; Parameters: "-m onmal.verify --pause"; WorkingDir: "{app}"; Description: "설치된 AI 모델 무결성 검사(원본 해시와 비교, 1~3분)"; Flags: postinstall unchecked skipifsilent
Filename: "{app}\{#AppExe}"; Description: "{#AppName} 실행"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; 자동 업데이트로 이름의 버전이 바뀐 실행 파일
Type: files; Name: "{app}\HoDol_Onmal_AI_v*.exe"
; 실행 중 생기는 캐시/로그 정리. 자막 결과(output)은 사용자 데이터라 남긴다.
Type: filesandordirs; Name: "{app}\runtime"
Type: filesandordirs; Name: "{app}\onmal"
Type: filesandordirs; Name: "{app}\logs"
Type: filesandordirs; Name: "{app}\_update"
Type: filesandordirs; Name: "{app}\_backup"
; AI 모델(프로그램 안 업데이트로 생긴 새 버전·보관본 포함)과 캐시도 지운다. 자막 결과(output)와 설정(config)은 남긴다.
Type: filesandordirs; Name: "{app}\models"
Type: filesandordirs; Name: "{app}\cache"
