# 실제 배포 폴더에서 업데이트 전체 흐름 시험: 실행기로 켜기 → 안내 창 → [지금 업데이트] → 종료·교체·다시 켜기, 되돌리기, 복구
# 사용: powershell -STA -File tests\update_e2e.ps1 -Root <시험용 Portable 폴더> -Zips <build.py code 로 만든 시험 버전 폴더들의 상위> -New <새 버전> [-Only apply,broken,two,crash] [-Real]
#   -Real: 시험 서버 대신 공개된 GitHub Release 로 (Root 의 버전은 낮춰 둘 것). 사용자가 쓰는 폴더에는 쓰지 말 것
param([string]$Root, [string]$Zips, [string]$New, [string]$Only = 'apply,broken,two,crash', [int]$Port = 9011, [switch]$Real, [string]$NewApp, [string]$Link)
$ErrorActionPreference = 'Stop'; [Console]::OutputEncoding = [Text.Encoding]::UTF8
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes, System.Windows.Forms, System.Drawing
Add-Type 'using System; using System.Runtime.InteropServices; public static class N { [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l); [DllImport("user32.dll")] public static extern bool SetProcessDPIAware(); [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out R r); [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr dc, uint f); public struct R { public int L, T, Ri, B; } }'
[void][N]::SetProcessDPIAware()
if (-not (Test-Path -LiteralPath "$Root\onmal_update_test.txt")) { "시험용 폴더가 아님(onmal_update_test.txt 없음): $Root"; exit 2 }
$A = [Windows.Automation.AutomationElement]; $TS = [Windows.Automation.TreeScope]; $App = [regex]::Match([IO.File]::ReadAllText("$Root\onmal\version.py"), 'APP_NAME = "([^"]+)"').Groups[1].Value; if (-not $NewApp) { $NewApp = $App }; $fail = 0
function Res([bool]$ok, $m) { if (-not $ok) { $script:fail++ }; "$(if ($ok) { '통과' } else { '실패' }) $m" }
function Ver { @([regex]::Matches([IO.File]::ReadAllText("$Root\onmal\version.py"), '(?m)^VERSION = "([\d.]+)"'))[-1].Groups[1].Value }      # 배포한 version.py 는 첫 줄이 예전 번호, 마지막 줄이 실제 버전
function Exes { @(Get-ChildItem -LiteralPath $Root -Filter *.exe) }
function Procs { @(Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name LIKE 'HoDol[_]Onmal[_]AI[_]v%' OR Name='StacyOnmalAI.exe'" | Where-Object { $_.ExecutablePath -like "$Root\*" }) }
function KillAll { foreach ($p in Procs) { Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue }; Start-Sleep 1 }
function All($name) { $ids = @(Procs | ForEach-Object { $_.ProcessId }); foreach ($w in $A::RootElement.FindAll($TS::Children, [Windows.Automation.Condition]::TrueCondition)) { try { if ($ids -contains $w.Current.ProcessId) { if ($w.Current.Name -eq $name) { $w }; foreach ($c in $w.FindAll($TS::Children, (New-Object Windows.Automation.PropertyCondition($A::ControlTypeProperty, [Windows.Automation.ControlType]::Window)))) { if ($c.Current.Name -eq $name) { $c } } } } catch {} } }
function Win($name, $sec = 90) { $end = (Get-Date).AddSeconds($sec); while ((Get-Date) -lt $end) { $w = @(All $name); if ($w) { return $w[0] }; Start-Sleep -Milliseconds 300 } }
function Btn($w, $name) { $w.FindFirst($TS::Descendants, (New-Object Windows.Automation.AndCondition((New-Object Windows.Automation.PropertyCondition($A::NameProperty, $name)), (New-Object Windows.Automation.PropertyCondition($A::ControlTypeProperty, [Windows.Automation.ControlType]::Button))))) }
function Click($w, $name) { $b = Btn $w $name; if (-not $b) { throw "단추 없음: $name" }; $b.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke() }
function CloseW($w) { [void][N]::PostMessage([IntPtr]$w.Current.NativeWindowHandle, 0x10, [IntPtr]::Zero, [IntPtr]::Zero); $end = (Get-Date).AddSeconds(20); while ((Procs) -and (Get-Date) -lt $end) { Start-Sleep -Milliseconds 300 } }
function Text($w) { ($w.FindAll($TS::Descendants, [Windows.Automation.Condition]::TrueCondition) | ForEach-Object { $_.Current.Name }) -join ' ' }
function Shot($w, $f) { $h = [IntPtr]$w.Current.NativeWindowHandle; $r = New-Object N+R; [void][N]::GetWindowRect($h, [ref]$r); $b = New-Object Drawing.Bitmap(($r.Ri - $r.L), ($r.B - $r.T)); $x = [Drawing.Graphics]::FromImage($b); $dc = $x.GetHdc(); [void][N]::PrintWindow($h, $dc, 2); $x.ReleaseHdc($dc); $x.Dispose(); $b.Save("$Root\$f"); $b.Dispose() }
function Go($ver) { if ($Real) { $env:ONMAL_UPDATE_URL = '' } elseif ($ver) { $env:ONMAL_UPDATE_URL = "http://127.0.0.1:$Port/v$ver/onmal_update.json" } else { $env:ONMAL_UPDATE_URL = 'off' }; Remove-Item -LiteralPath "$Root\cache\update_info.json" -ErrorAction SilentlyContinue; Start-Process (Exes)[0].FullName }
if (Procs) { '이 폴더의 프로그램이 이미 켜져 있음'; exit 2 }
# 오른쪽 모니터에서 뜨게
$scr = @([System.Windows.Forms.Screen]::AllScreens | Where-Object { -not $_.Primary } | Sort-Object { $_.Bounds.X })[-1]
$env:QT_QPA_PLATFORM = ''; $env:X = if ($scr) { $scr.Bounds.X + 60 } else { 60 }; $env:Y = if ($scr) { $scr.Bounds.Y + 60 } else { 60 }
$env:PYTHONUTF8 = '1'
& "$Root\runtime\python.exe" -c "import os; from PySide6.QtCore import QSettings, QPoint; from PySide6.QtWidgets import QApplication, QWidget; from PySide6.QtGui import QGuiApplication; a = QApplication([]); s = max(a.screens(), key=lambda s: s.geometry().x()); w = QWidget(); g = s.availableGeometry(); w.setGeometry(g.x() + 40, g.y() + 60, 1300, 800); q = QSettings(os.path.join(r'$Root', 'config', 'settings.ini'), QSettings.IniFormat); q.setValue('window/geometry', w.saveGeometry()); q.setValue('test/keep', 'yes'); [q.remove(k) for k in ('update/skip', 'update/snooze_until')]; q.sync()"
[IO.File]::WriteAllText("$Root\output\내 자막.srt", '사용자 파일')
function Kept { ([IO.File]::ReadAllText("$Root\config\settings.ini") -match 'keep=yes') -and ([IO.File]::ReadAllText("$Root\output\내 자막.srt") -eq '사용자 파일') }
$srv = if (-not $Real) { Start-Process python -ArgumentList "-m http.server $Port --bind 127.0.0.1" -WorkingDirectory $Zips -WindowStyle Hidden -PassThru }
$want = $Only.Split(','); $old = Ver; $notice = "업데이트 안내 — $App"
try {
    if ($want -contains 'broken') {
        '=== broken: 켜지지 않는 새 버전 ==='
        Go "$New-broken"; $u = Win $notice; Click $u '지금 업데이트'; $m = Win '업데이트' 120
        Res ([bool]$m -and (Text $m) -like '*이전 버전으로 되돌렸습니다*' -and (Ver) -eq $old) "이전 버전 $old 으로 되돌아가 다시 켜지고 이유를 알림"
        KillAll; Res (Kept) '설정·사용자 파일 그대로'
    }
    if ($want -contains 'two') {
        '=== two: 창이 두 개 켜져 있을 때 ==='
        Go ''; $w1 = Win "$App $old"; Start-Sleep 3; Go $New; $u = Win $notice; Click $u '지금 업데이트'; $m = Win '업데이트' 60
        Res ([bool]$m -and (Text $m) -like '*하나 더 켜져 있거나*' -and (Ver) -eq $old) '바꾸지 않고 이유를 알림'
        KillAll
    }
    if ($want -contains 'crash') {
        '=== crash: 도중에 꺼짐 ==='
        [void][IO.Directory]::CreateDirectory("$Root\_backup"); [void][IO.Directory]::CreateDirectory("$Root\_update")
        [IO.Directory]::Move("$Root\onmal", "$Root\_backup\onmal_crash"); [IO.File]::WriteAllText("$Root\_update\backup.txt", '_backup\onmal_crash')
        Go ''; $w = Win "$App $old"; Res ([bool]$w -and -not (Test-Path -LiteralPath "$Root\_update\backup.txt")) "두 이름 바꾸기 사이에 꺼짐 -> 다음에 켤 때 $old 로 복구"
        Start-Sleep 3; CloseW $w
        [IO.Directory]::Move("$Root\onmal", "$Root\_backup\onmal_crash"); [void][IO.Directory]::CreateDirectory("$Root\onmal"); [IO.File]::WriteAllText("$Root\onmal\__main__.py", ''); [IO.File]::WriteAllText("$Root\_update\backup.txt", '_backup\onmal_crash'); Remove-Item -LiteralPath "$Root\_update\started.txt" -ErrorAction SilentlyContinue
        Go ''; $w = Win "$App $old"; Res ([bool]$w -and -not (Test-Path -LiteralPath "$Root\_update\backup.txt")) "바꾼 뒤 확인 전에 꺼지고 새 파일이 깨짐 -> $old 로 복구"
        Start-Sleep 3; CloseW $w
        Go $New; $u = Win $notice; Click $u '지금 업데이트'; $end = (Get-Date).AddSeconds(60); do { $p = Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" | Where-Object { $_.CommandLine -like '*apply_update.py*' -and $_.ExecutablePath -like "$Root\*" } } while (-not $p -and (Get-Date) -lt $end)
        Stop-Process -Id $p.ProcessId -Force; Start-Sleep 4; KillAll
        Go ''; $v = Ver; $w = Win "$App $v"; Res ([bool]$w) "업데이트 실행기를 강제로 끔 -> 다시 켜면 온전한 버전($v)"; Start-Sleep 3; if ($w) { CloseW $w }; KillAll
        Get-ChildItem -LiteralPath "$Root\_update" -Filter 'x_*' | ForEach-Object { $_.LastWriteTime = (Get-Date).AddDays(-2) }   # 강제로 꺼서 남은 받기 폴더: 하루 지나면 다음 업데이트 때 정리되는지 아래에서 확인
    }
    if ($want -contains 'apply') {
        '=== apply: 내려받기 -> 적용 -> 다시 켜기 ==='
        Go $New; $u = Win $notice; Res ([bool]$u -and ((Text $u) -like "*$old*$New*" -or (Text $u) -like "*$old*$($New -replace '\.(\d)$', '$1')*")) "안내 창: $old -> $New"; Shot $u 'notice.png'
        $t = Get-Date; Click $u '지금 업데이트'; $w = Win "$NewApp $New" 150
        Res ([bool]$w -and (Ver) -eq $New) "새 버전 $New 이 스스로 켜짐 ($([int]((Get-Date) - $t).TotalSeconds)초)"
        Start-Sleep 6; Shot $w 'after.png'
        Res (@(All $notice).Count -eq 0) '다시 안내하지 않음'
        Res ((Kept) -and (Test-Path -Path "$Root\_backup\onmal_v${old}_*") -and -not (Test-Path -LiteralPath "$Root\_update\backup.txt") -and -not (Test-Path -Path "$Root\_update\x_*")) '설정·사용자 파일 그대로, 이전 버전 보관, 임시 파일 정리됨'
        $x = Exes; Res ($x.Count -eq 1 -and $x[0].Name -eq "HoDol_Onmal_AI_v$New.exe" -and (Get-FileHash -LiteralPath $x[0].FullName).Hash -eq (Get-FileHash -LiteralPath "$Root\onmal\launcher.exe").Hash) "실행 파일은 새 버전 이름 하나만: $($x.Name -join ', ')"
        if ($Link) { $l = (New-Object -ComObject WScript.Shell).CreateShortcut($Link); Res ($l.TargetPath -eq $x[0].FullName) "바로 가기가 새 실행 파일을 가리킴" }
        CloseW $w; Res (-not (Procs)) '정상 종료'
    }
} catch { Res $false "중단: $_" } finally { KillAll; if ($srv) { Stop-Process -Id $srv.Id -Force -ErrorAction SilentlyContinue } }
"=== 끝 (실패 $fail) ==="
