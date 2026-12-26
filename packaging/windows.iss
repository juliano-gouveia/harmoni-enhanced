; Installer for one Windows user, so it needs no administrator rights.
; Build with: ISCC.exe /DAppVersion=1.6.1 packaging\windows.iss

[Setup]
AppId={{5C0B6C0E-6B7B-4C53-9C0B-7B0B6A0F7E21}
AppName=HARMONI Enhanced
AppVersion={#AppVersion}
AppPublisher=juliano-gouveia
AppPublisherURL=https://github.com/juliano-gouveia/harmoni-enhanced
DefaultDirName={localappdata}\Programs\HARMONI Enhanced
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SourceDir=..
OutputDir=.
OutputBaseFilename=HARMONI-Enhanced-Setup
SetupIconFile=gui\resources\icons\app\app_icon.ico
UninstallDisplayIcon={app}\HARMONI.exe
LicenseFile=LICENSE
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: desktopicon; Description: "Create a desktop shortcut"; Flags: unchecked

; Files of an older version could be loaded by the new one
[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "release_win\HARMONI-Enhanced\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
; Tells the app to keep its data in the user's folder, see constants.py
Source: "packaging\installed"; DestDir: "{app}"

[Icons]
Name: "{userprograms}\HARMONI Enhanced"; Filename: "{app}\HARMONI.exe"
Name: "{userdesktop}\HARMONI Enhanced"; Filename: "{app}\HARMONI.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\HARMONI.exe"; Description: "Open HARMONI Enhanced"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\_internal"
