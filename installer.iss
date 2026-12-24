; YuklaPro o'rnatuvchisi (Inno Setup 6). Yig'ish: build.bat (oxirgi qadam)
; yoki qo'lda: ISCC.exe installer.iss  ->  dist\YuklaPro-Setup-<versiya>.exe

#define AppName "YuklaPro"
#ifndef AppVersion
  #define AppVersion "2.0.0"
#endif

[Setup]
AppId={{6B0F3C1E-4D7A-4C8B-9E2F-8A1D5B3C7E90}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppName}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
; administrator huquqisiz ham o'rnatiladi (foydalanuvchi o'zi tanlaydi)
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=dist
OutputBaseFilename={#AppName}-Setup-{#AppVersion}
SetupIconFile=assets\icon.ico
UninstallDisplayIcon={app}\{#AppName}.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; eski nom (MusicYukla, 1.3.x gacha): yorliqlar va exe qolib ketmasin
Type: files; Name: "{autoprograms}\MusicYukla.lnk"
Type: files; Name: "{autodesktop}\MusicYukla.lnk"
Type: files; Name: "{app}\MusicYukla.exe"
Type: files; Name: "{app}\MusicYukla.exe.old-update"
; yangilashda eski versiyaning kutubxonalari aralashib qolmasin
Type: filesandordirs; Name: "{app}\_internal"

[Files]
; "onedir" yig'ma: har ochilishda %TEMP% ga hech narsa ochilmaydi -> tez ishga tushadi
Source: "dist\{#AppName}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppName}.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppName}.exe"; Tasks: desktopicon

[Registry]
; "Windows bilan birga ishga tushish" yozuvini dastur o'zi yaratadi (Sozlamalar); o'chirishda olib tashlanadi
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "{#AppName}"; Flags: uninsdeletevalue dontcreatekey

; eski nomdagi autostart yozuvi (dastur yoqilgan bo'lsa birinchi ochilishda yangisini o'zi yozadi)
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "MusicYukla"; Flags: deletevalue

[Run]
Filename: "{app}\{#AppName}.exe"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
; dastur ichidagi yangilanish (to'liq installer, /SILENT /RELAUNCH): tugagach dastur qayta ochiladi
Filename: "{app}\{#AppName}.exe"; Parameters: "--resume"; Flags: nowait runasoriginaluser; Check: RelaunchRequested

[UninstallDelete]
Type: files; Name: "{app}\selftest.txt"
; dastur ichidagi yangilanish qo'shgan (installer bilmaydigan) fayllar ham o'chsin
Type: filesandordirs; Name: "{app}\_internal"
Type: files; Name: "{app}\*.old-update"
Type: files; Name: "{app}\manifest.json"

[Code]
function RelaunchRequested(): Boolean;
var i: Integer;
begin
  Result := False;
  for i := 1 to ParamCount do
    if CompareText(ParamStr(i), '/RELAUNCH') = 0 then Result := True;
end;
