; The Windows installer. scripts/package-win.mjs runs it with Inno Setup and says the version and where the app is.
; It installs for one person, so it never asks for an administrator, and it has no questions to answer.

[Setup]
AppId={{6B1C9B0E-4F0B-4C0B-9D55-3B0E5C2F7A41}
AppName=Pop Rocks
AppVersion={#Version}
AppVerName=Pop Rocks {#Version}
AppPublisher=Pop Rocks
AppPublisherURL=https://github.com/henrykozloff/pop-rocks
DefaultDirName={autopf}\Pop Rocks
PrivilegesRequired=lowest
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
SetupIconFile=..\brand\icon.ico
UninstallDisplayIcon={app}\Pop Rocks.exe
VersionInfoVersion={#Version}

; An update takes the old version's files out first. The buildings someone saved are kept somewhere else.
[InstallDelete]
Type: filesandordirs; Name: "{app}\resources"

[Files]
Source: "{#App}\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Pop Rocks"; Filename: "{app}\Pop Rocks.exe"; AppUserModelID: "dev.poprocks.app"
Name: "{autodesktop}\Pop Rocks"; Filename: "{app}\Pop Rocks.exe"; AppUserModelID: "dev.poprocks.app"

[Run]
Filename: "{app}\Pop Rocks.exe"; Description: "Open Pop Rocks"; Flags: nowait postinstall skipifsilent
