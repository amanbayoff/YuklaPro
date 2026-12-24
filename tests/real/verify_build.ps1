# DIQQAT: $s (ish papkasi) sessiyaning vaqtinchalik papkasiga yozilgan - ishlatishdan oldin o'zgartiring.
# Kerak: shu papkadagi bench_start.ps1 ($s ga ko'chiring); upgrade_test uchun $s\v100\YuklaPro-Setup-1.0.0.exe.
param([string]$Tag = "x")
# build.bat -> selftest (papka + portable) -> installer jim o'rnatish -> o'rnatilgan selftest -> o'chirish
$ErrorActionPreference = "Continue"
$proj = (Resolve-Path "$PSScriptRoot\..\..").Path
$s = "$env:TEMP\yuklapro-test"
Set-Location $proj
$sw = [Diagnostics.Stopwatch]::StartNew()
cmd /c "`"$proj\build.bat`" < nul > `"$s\build_$Tag.log`" 2>&1"
"BUILD EXIT=$LASTEXITCODE ($([int]$sw.Elapsed.TotalSeconds) s)"
Get-Content "$s\build_$Tag.log" -Encoding utf8 | Select-String 'TAYYOR|XATO|chiqarildi|OGOHLANTIRISH|libmp3lame|ffmpeg' | ForEach-Object { "  " + $_.Line }
Get-ChildItem "$proj\dist" -File | ForEach-Object { "  {0}  {1:N1} MB" -f $_.Name, ($_.Length / 1MB) }
"  dist\YuklaPro\  {0:N1} MB" -f ((Get-ChildItem "$proj\dist\YuklaPro" -Recurse -File | Measure-Object Length -Sum).Sum / 1MB)
foreach ($e in "$proj\dist\YuklaPro\YuklaPro.exe", "$proj\dist\YuklaPro-Portable.exe") {
    $t = Join-Path (Split-Path $e) selftest.txt; Remove-Item $t -ErrorAction SilentlyContinue
    $p = Start-Process $e -ArgumentList '--selftest' -PassThru -Wait
    "SELFTEST $(Split-Path $e -Leaf) EXIT=$($p.ExitCode): " + ((Get-Content $t -Encoding utf8 | Select-String 'video test|NATIJA' | ForEach-Object Line) -join ' | ')
    Remove-Item $t -ErrorAction SilentlyContinue
}
$d = "$s\inst_$Tag"; Remove-Item $d -Recurse -Force -ErrorAction SilentlyContinue
$p = Start-Process "$proj\dist\YuklaPro-Setup-1.1.0.exe" -ArgumentList "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CURRENTUSER /NOICONS /TASKS=`"`" /DIR=`"$d`"" -PassThru -Wait
"INSTALL EXIT=$($p.ExitCode)  {0:N1} MB, {1} files" -f ((Get-ChildItem $d -Recurse -File | Measure-Object Length -Sum).Sum / 1MB), (Get-ChildItem $d -Recurse -File).Count
$p = Start-Process "$d\YuklaPro.exe" -ArgumentList '--selftest' -PassThru -Wait
"INSTALLED SELFTEST EXIT=$($p.ExitCode): " + ((Get-Content "$d\selftest.txt" -Encoding utf8 | Select-String 'ffmpeg:|video test|NATIJA' | ForEach-Object Line) -join ' | ')
$env:MUSICYUKLA_NO_FIRSTRUN = "1"
$sw = [Diagnostics.Stopwatch]::StartNew(); $app = Start-Process "$d\YuklaPro.exe" -PassThru
while ($sw.ElapsedMilliseconds -lt 30000 -and -not (Get-Process YuklaPro -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 })) { Start-Sleep -Milliseconds 20 }
"INSTALLED GUI window after $($sw.ElapsedMilliseconds) ms"; Start-Sleep 8
Get-Process YuklaPro -ErrorAction SilentlyContinue | Stop-Process -Force -Confirm:$false; Start-Sleep 2
$p = Start-Process "$d\unins000.exe" -ArgumentList "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART" -PassThru -Wait; Start-Sleep 4
"UNINSTALL EXIT=$($p.ExitCode) folder_left=$(Test-Path $d) files_left=$(@(Get-ChildItem $d -Recurse -File -ErrorAction SilentlyContinue).Count)"
$log = "$env:APPDATA\YuklaPro\error.log"
if (Test-Path $log) { "error.log (oxirgi 5 qator):"; Get-Content $log -Tail 5 } else { "error.log yo'q" }
Get-ChildItem $env:TEMP -Directory -Filter '_MEI*' | Where-Object { $_.CreationTime -gt (Get-Date).Date } | ForEach-Object { Remove-Item $_.FullName -Recurse -Force -Confirm:$false -ErrorAction SilentlyContinue }
