; The Windows installer. Run by build_windows.py, after it has made the game folder.
;
; It installs for one person and needs no administrator, because the game keeps
; its parks and word files beside itself and has to be able to write there.
; Installing a newer one over it leaves parks alone, and so does uninstalling:
; only files this put there are ever taken away.

[Setup]
AppId={{7D1B6C1E-52C8-4E0B-9C0E-5B7E3A0F6D21}
AppName=Time for Family
AppVersion=1.0
AppPublisher=Glasswings
AppPublisherURL=https://github.com/glasswings-lang/time-for-family
DefaultDirName={localappdata}\Programs\Time for Family
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=Time-for-Family-Setup
Compression=lzma
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayName=Time for Family
CloseApplications=yes
RestartApplications=no

[Tasks]
Name: "desktopicon"; Description: "Put Time for Family on the desktop"

[Files]
Source: "..\dist\Time for Family\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Time for Family"; Filename: "{app}\Time for Family.exe"
Name: "{autodesktop}\Time for Family"; Filename: "{app}\Time for Family.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Time for Family.exe"; Description: "Play now"; Flags: nowait postinstall skipifsilent
