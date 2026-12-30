; The Windows installer. Run by build_windows.py, after it has made the game folder.
;
; It installs for one person and needs no administrator, because the game keeps
; its parks and word files beside itself and has to be able to write there.
; Installing a newer one over it leaves parks alone, and so does uninstalling:
; only files this put there are ever taken away.

; try_it.py installs under another name and id: under this one, taking its copy
; away again would take the Start menu entry of the one really installed.
#define Version Trim(FileRead(FileOpen("..\VERSION")))
#ifndef From
#define From "..\dist\Time for Family"
#endif
#ifndef Guid
#define Guid "7D1B6C1E-52C8-4E0B-9C0E-5B7E3A0F6D21"
#define Title "Time for Family"
#endif

[Setup]
AppId={{{#Guid}}
AppName={#Title}
AppVersion={#Version}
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
UninstallDisplayName={#Title}
CloseApplications=yes
RestartApplications=no

[Tasks]
Name: "desktopicon"; Description: "Put Time for Family on the desktop"

[Files]
Source: "{#From}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#Title}"; Filename: "{app}\Time for Family.exe"
Name: "{autodesktop}\{#Title}"; Filename: "{app}\Time for Family.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Time for Family.exe"; Description: "Play now"; Flags: nowait postinstall skipifsilent
; The game updating itself (tff_update.py) asks to be opened again.
Filename: "{app}\Time for Family.exe"; Flags: nowait skipifnotsilent; Check: Reopen

[Code]
function Reopen: Boolean;
begin
  Result := ExpandConstant('{param:REOPEN|no}') = 'yes';
end;
