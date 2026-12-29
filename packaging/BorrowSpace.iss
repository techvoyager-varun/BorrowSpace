; The input directory is the same staged app that goes into the portable ZIP.
#define Project "https://github.com/techvoyager-varun/BorrowSpace"
#define Release GetStringFileInfo(Payload + "\BorrowSpace.exe", "ProductVersion")
#define Numeric GetVersionNumbersString(Payload + "\BorrowSpace.exe")

[Setup]
AppId=io.github.techvoyager-varun.BorrowSpace
AppName=BorrowSpace
AppVersion={#Release}
AppPublisher=BorrowSpace contributors
AppPublisherURL={#Project}
AppUpdatesURL={#Project}/releases
AppSupportURL={#Project}/blob/main/SUPPORT.md
VersionInfoDescription=BorrowSpace Setup
VersionInfoProductName=BorrowSpace
VersionInfoVersion={#Numeric}
VersionInfoTextVersion={#Release}
VersionInfoProductVersion={#Numeric}
VersionInfoProductTextVersion={#Release}
OutputBaseFilename=BorrowSpace-{#Release}-windows-x64-setup
SetupIconFile={#AppIcon}
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
MinVersion=10.0
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\BorrowSpace
DisableDirPage=yes
DisableProgramGroupPage=yes
UsePreviousAppDir=no
UninstallDisplayIcon={app}\BorrowSpace.exe
UninstallDisplayName=BorrowSpace
; Never request that a running transfer be closed automatically.
CloseApplications=no
RestartApplications=no

[Files]
Source: "{#Payload}\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{userprograms}\BorrowSpace"; Filename: "{app}\BorrowSpace.exe"; WorkingDir: "{app}"

[Run]
Filename: "{app}\BorrowSpace.exe"; Description: "Open BorrowSpace"; Flags: nowait postinstall skipifsilent
