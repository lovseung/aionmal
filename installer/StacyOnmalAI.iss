; Stacy Onmal AI 설치 프로그램 (Inno Setup). build.py가 /DAppVer, /DSrcDir 를 넘긴다. 내용물은 Portable과 동일.
#ifndef AppVer
  #define AppVer "1.0"
#endif
#define AppName "Stacy Onmal AI"
#define AppId "StacyOnmalAI"
[Setup]
AppId={{244C8071-7E5B-463C-B350-AD8022F47A7B}
AppName={#AppName}
AppVersion={#AppVer}
AppPublisher=Stacy
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
AllowNoIcons=yes
; 설치 경로 지정 페이지, 시작 메뉴 그룹 페이지 제공 (기본값 유지)
OutputDir=..\dist\Setup
OutputBaseFilename={#AppId}_Setup_v{#AppVer}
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
UninstallDisplayIcon={app}\{#AppId}.exe
UninstallDisplayName={#AppName}
SetupLogging=yes

[Languages]
Name: "korean"; MessagesFile: "compiler:Languages\Korean.isl"

[Tasks]
Name: "desktopicon"; Description: "바탕 화면에 바로가기 만들기"; GroupDescription: "추가 작업:"

[Files]
; 실행 시험 중 Portable 폴더에 생긴 모델·캐시·로그·설정은 넣지 않는다
Source: "{#SrcDir}\*"; DestDir: "{app}"; Excludes: "\models\*,\cache\*,\logs\*,\config\*,\output\*,__pycache__"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppId}.exe"; WorkingDir: "{app}"; IconFilename: "{app}\onmal\assets\app.ico"
Name: "{group}\{#AppName} 제거"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppId}.exe"; WorkingDir: "{app}"; IconFilename: "{app}\onmal\assets\app.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppId}.exe"; Description: "{#AppName} 실행"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; 실행 중 생기는 캐시/로그 정리. 자막 결과(output)은 사용자 데이터라 남긴다.
Type: filesandordirs; Name: "{app}\runtime"
Type: filesandordirs; Name: "{app}\onmal"
Type: filesandordirs; Name: "{app}\logs"
; 첫 실행 때 받은 AI 모델(약 12GB)과 캐시도 지운다. 자막 결과(output)와 설정(config)은 남긴다.
Type: filesandordirs; Name: "{app}\models"
Type: filesandordirs; Name: "{app}\cache"
