# DIQQAT: $s (ish papkasi) sessiyaning vaqtinchalik papkasiga yozilgan - ishlatishdan oldin o'zgartiring.
# Kerak: shu papkadagi bench_start.ps1 ($s ga ko'chiring); upgrade_test uchun $s\v100\YuklaPro-Setup-1.0.0.exe.
# 1.0.0 ni o'rnatish -> foydalanuvchi sozlamalari/tarixi -> ochilish vaqti -> 1.1.0 ni ustidan o'rnatish -> tekshirish
# -> ochilish vaqti -> autostart yozuvi -> o'chirish. Foydalanuvchining haqiqiy APPDATA siga tegmaydi (alohida papka).
$ErrorActionPreference = "Continue"
$s = "$env:TEMP\yuklapro-test"
$proj = (Resolve-Path "$PSScriptRoot\..\..").Path
$d = "$s\upg"; $ta = "$s\upg_appdata"
Remove-Item $d, $ta -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force "$ta\YuklaPro" | Out-Null
$realAppData = $env:APPDATA
$env:APPDATA = $ta; $env:MUSICYUKLA_NO_FIRSTRUN = "1"
$inst = "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CURRENTUSER /NOICONS /TASKS=`"`" /DIR=`"$d`""
try {
    $p = Start-Process "$s\v100\YuklaPro-Setup-1.0.0.exe" -ArgumentList $inst -PassThru -Wait
    "1.0.0 INSTALL EXIT=$($p.ExitCode)"
    # foydalanuvchi 1.0.0 da sozlamalarni o'zgartirgan: fayl 1.0.0 ning o'z config.py kodi bilan yoziladi
    & "$proj\.venv\Scripts\python.exe" "$s\make_settings100.py" "$s\cfg100" "$ta"
    $sj = Get-Content "$ta\YuklaPro\settings.json" -Raw -Encoding utf8 | ConvertFrom-Json
    "1.0.0 settings.json: kalitlar=$(@($sj.PSObject.Properties).Count), parallel=$($sj.parallel), quality=$($sj.quality), settings_version=$($sj.settings_version)"
    & "$proj\.venv\Scripts\python.exe" "$s\make_history.py" "$proj"
    # 1.0.0 shu sozlamalar bilan ochiladi (o'qiy olishini tekshirish)
    $a = Start-Process "$d\YuklaPro.exe" -PassThru; Start-Sleep 8; Get-Process YuklaPro -ErrorAction SilentlyContinue | Stop-Process -Force; Start-Sleep 2
    $hist0 = (Get-FileHash (Get-ChildItem "$ta\YuklaPro\history*.json" | Select -First 1).FullName).Hash
    "1.0.0 ochilish vaqti (installed, test APPDATA):"
    "run,window_ms,ws_MB,private_MB,procs"; & "$s\bench_start.ps1" -Exe "$d\YuklaPro.exe" -Runs 4 -IdleSec 8

    $p = Start-Process "$proj\dist\YuklaPro-Setup-1.1.0.exe" -ArgumentList $inst -PassThru -Wait
    "1.1.0 USTIDAN INSTALL EXIT=$($p.ExitCode)"
    $ver = (Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{6B0F3C1E-4D7A-4C8B-9E2F-8A1D5B3C7E90}_is1' -ErrorAction SilentlyContinue).DisplayVersion
    "ro'yxatdagi versiya: $ver | papka: {0:N1} MB, {1} fayl" -f ((Get-ChildItem $d -Recurse -File | Measure Length -Sum).Sum/1MB), (Get-ChildItem $d -Recurse -File).Count
    $p = Start-Process "$d\YuklaPro.exe" -ArgumentList '--selftest' -PassThru -Wait
    "1.1.0 SELFTEST EXIT=$($p.ExitCode): " + ((Get-Content "$d\selftest.txt" -Encoding utf8 | Select-String 'yt-dlp|video test|NATIJA' | % Line) -join ' | ')
    "1.1.0 ochilish vaqti (o'sha joy, o'sha APPDATA):"
    "run,window_ms,ws_MB,private_MB,procs"; & "$s\bench_start.ps1" -Exe "$d\YuklaPro.exe" -Runs 4 -IdleSec 8
    $sj2 = Get-Content "$ta\YuklaPro\settings.json" -Raw -Encoding utf8 | ConvertFrom-Json
    "1.1.0 dan keyin sozlamalar: quality=$($sj2.quality) theme=$($sj2.theme) language=$($sj2.language) max_name_len=$($sj2.max_name_len) dir=$($sj2.download_dir)"
    "  yangi kalitlar: auto_resume=$($sj2.auto_resume) normalize=$($sj2.normalize) notify=$($sj2.notify) autostart=$($sj2.autostart) parallel=$($sj2.parallel) settings_version=$($sj2.settings_version)"
    $hist1 = (Get-FileHash (Get-ChildItem "$ta\YuklaPro\history*.json" | Select -First 1).FullName).Hash
    & "$proj\.venv\Scripts\python.exe" -c "import sys; sys.path.insert(0, r'$proj'); from app.history import History; print('  tarix 1.1.0 dan keyin:', [x['title'] for x in History().recent(100)])"
    "  tarix fayli o'zgarmadimi: $($hist0 -eq $hist1)"
    # autostart: sozlamada yoqilgan -> 1.1.0 o'zi Run yozuvini yaratadi
    $sj2 | Add-Member -NotePropertyName autostart -NotePropertyValue $true -Force; $sj2 | ConvertTo-Json | Set-Content "$ta\YuklaPro\settings.json" -Encoding utf8
    $a = Start-Process "$d\YuklaPro.exe" -PassThru; Start-Sleep 8; Get-Process YuklaPro -ErrorAction SilentlyContinue | Stop-Process -Force; Start-Sleep 2
    $run = (Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name YuklaPro -ErrorAction SilentlyContinue).YuklaPro
    "Run yozuvi (dastur yaratdi): $run"
    $p = Start-Process "$d\unins000.exe" -ArgumentList "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART" -PassThru -Wait; Start-Sleep 4
    $run2 = (Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name YuklaPro -ErrorAction SilentlyContinue).YuklaPro
    "UNINSTALL EXIT=$($p.ExitCode) papka qoldimi=$(Test-Path $d) | Run yozuvi o'chdimi=$([string]::IsNullOrEmpty($run2)) | foydalanuvchi ma'lumotlari qoldimi=$(Test-Path "$ta\YuklaPro\settings.json")"
} finally {
    if ((Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name YuklaPro -ErrorAction SilentlyContinue)) {
        Remove-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name YuklaPro; "OGOHLANTIRISH: Run yozuvi qo'lda o'chirildi"
    }
    $env:APPDATA = $realAppData
    Get-ChildItem $env:TEMP -Directory -Filter '_MEI*' | ? { $_.CreationTime -gt (Get-Date).AddHours(-2) } | % { Remove-Item $_.FullName -Recurse -Force -ErrorAction SilentlyContinue }
}
