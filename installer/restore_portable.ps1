# HoDol Onmal AI — 받은 배포 파일 검사 및 Portable 복원 (Windows PowerShell 5.1 이상)
# 사용: 이 스크립트를 받은 파일들과 같은 폴더에 두고 실행. -CheckOnly 를 주면 검사만 합니다.
#   1) SHA256SUMS.txt 기준으로 받은 파일이 모두 있고 손상되지 않았는지 검사
#   2) (Portable) zip 조각을 모두 같은 폴더에 풀기 → 2GB 넘는 모델 파일 조각을 이어 붙이기 → 원래 해시와 비교
#   3) 모델 폴더 manifest.json 기준으로 모든 모델 파일을 다시 검사
# 이미 풀어 둔 폴더가 있으면 덮어쓰지 않고 멈춥니다.
param([switch]$CheckOnly)
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $here
function Say($t, $c = "Gray") { Write-Host $t -ForegroundColor $c }
function Fail($t) { Say "`n실패: $t" Red; if (-not $env:ONMAL_NOPAUSE) { Read-Host "`n창을 닫으려면 Enter 키를 누르세요" }; exit 1 }

Say "HoDol Onmal AI — 받은 파일 검사$(if (-not $CheckOnly) { ' 및 Portable 복원' })`n" Cyan
if (-not (Test-Path "SHA256SUMS.txt")) { Fail "SHA256SUMS.txt 가 없습니다. 릴리스의 모든 파일을 같은 폴더에 받아 주세요." }
$sums = @{}
foreach ($line in Get-Content "SHA256SUMS.txt" -Encoding UTF8) {
    if ($line -match '^([0-9a-f]{64})\s+\*?(.+)$') { $sums[$matches[2].Trim()] = $matches[1] }
}
$manifest = Get-Content "restore_manifest.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$portableFiles = @($manifest.zips) + @($manifest.big_files | ForEach-Object { $_.parts }) + @("restore_manifest.json")
$setupFiles = @($manifest.setup_files)

# 1) 받은 파일 검사: Portable 묶음과 Setup 묶음 중 받은 쪽만 검사
$want = @()
$hasPortable = ($portableFiles | Where-Object { Test-Path $_ }).Count -gt 1
$hasSetup = ($setupFiles | Where-Object { Test-Path $_ }).Count -gt 0
if ($hasPortable) { $want += $portableFiles }
if ($hasSetup) { $want += $setupFiles }
if (-not $want) { Fail "검사할 배포 파일이 없습니다." }
$missing = @($want | Where-Object { -not (Test-Path $_) })
if ($missing) { Fail ("빠진 파일 " + $missing.Count + "개: " + ($missing -join ", ")) }
$i = 0; $bad = @()
foreach ($f in $want) {
    $i++
    Write-Progress -Activity "받은 파일 검사(SHA-256)" -Status "$f" -PercentComplete (100 * $i / $want.Count)
    $h = (Get-FileHash $f -Algorithm SHA256).Hash.ToLower()
    if ($h -ne $sums[$f]) { $bad += $f }
}
Write-Progress -Activity "받은 파일 검사(SHA-256)" -Completed
if ($bad) { Fail ("손상된 파일 " + $bad.Count + "개(다시 받으세요): " + ($bad -join ", ")) }
Say ("받은 파일 " + $want.Count + "개 모두 정상입니다." + $(if ($hasSetup) { " Setup: " + $setupFiles[0] + " 를 실행하면 설치됩니다." })) Green
if ($CheckOnly -or -not $hasPortable) { if (-not $env:ONMAL_NOPAUSE) { Read-Host "`n창을 닫으려면 Enter 키를 누르세요" }; exit 0 }

# 2) Portable 복원
$top = Join-Path $here $manifest.top
if (Test-Path $top) { Fail "이미 '$($manifest.top)' 폴더가 있습니다. 덮어쓰지 않습니다. 기존 폴더를 다른 이름으로 옮긴 뒤 다시 실행하세요." }
Add-Type -AssemblyName System.IO.Compression.FileSystem
$i = 0
foreach ($z in $manifest.zips) {
    $i++
    Say "압축 푸는 중 ($i/$($manifest.zips.Count)): $z"
    [System.IO.Compression.ZipFile]::ExtractToDirectory((Join-Path $here $z), $here)
}
foreach ($b in $manifest.big_files) {
    $dst = Join-Path $here ($manifest.top + "/" + $b.path)
    New-Item -ItemType Directory -Force (Split-Path -Parent $dst) | Out-Null
    Say "큰 파일 잇는 중: $($b.path) (조각 $($b.parts.Count)개)"
    $out = [System.IO.File]::Open($dst, [System.IO.FileMode]::CreateNew)
    try { foreach ($p in $b.parts) { $in = [System.IO.File]::OpenRead((Join-Path $here $p)); try { $in.CopyTo($out, 8MB) } finally { $in.Close() } } }
    finally { $out.Close() }
    $h = (Get-FileHash $dst -Algorithm SHA256).Hash.ToLower()
    if ($h -ne $b.sha256) { Fail "이어 붙인 파일이 원본과 다릅니다: $($b.path)" }
}

# 3) 모델 전체 검사(manifest.json 기준)
$n = 0; $bad = @()
foreach ($m in Get-ChildItem (Join-Path $top "models") -Directory) {
    $mf = Join-Path $m.FullName "manifest.json"
    if (-not (Test-Path $mf)) { continue }
    $man = Get-Content $mf -Raw -Encoding UTF8 | ConvertFrom-Json
    foreach ($p in $man.files.PSObject.Properties) {
        $n++
        $f = Join-Path $m.FullName $p.Name
        Write-Progress -Activity "모델 파일 검사(SHA-256)" -Status "$($m.Name)/$($p.Name)"
        if (-not (Test-Path $f)) { $bad += "$($m.Name)/$($p.Name) 없음"; continue }
        if ((Get-FileHash $f -Algorithm SHA256).Hash.ToLower() -ne $p.Value.sha256) { $bad += "$($m.Name)/$($p.Name) 손상" }
    }
}
Write-Progress -Activity "모델 파일 검사(SHA-256)" -Completed
if ($bad) { Fail ("모델 파일 문제 " + $bad.Count + "개: " + ($bad -join ", ")) }
Say "`n복원 완료: $($manifest.top) (모델 파일 $n 개 모두 정상)" Green
Say "그 폴더의 HoDol_Onmal_AI_v(버전).exe 를 실행하세요. 받은 zip·조각 파일은 이제 지워도 됩니다." Green
if (-not $env:ONMAL_NOPAUSE) { Read-Host "`n창을 닫으려면 Enter 키를 누르세요" }
