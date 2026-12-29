; The input directory is the same staged app that goes into the portable ZIP.
#define Project "https://github.com/techvoyager-varun/BorrowSpace"
#define Release GetStringFileInfo(Payload + "\Borrow Space.exe", "ProductVersion")
#define Numeric GetVersionNumbersString(Payload + "\Borrow Space.exe")
#define StableId "io.github.techvoyager-varun.BorrowSpace"

[Setup]
AppId={#StableId}
AppName=Borrow Space
AppVersion={#Release}
AppPublisher=Borrow Space contributors
AppPublisherURL={#Project}
AppUpdatesURL={#Project}/releases
AppSupportURL={#Project}/blob/main/SUPPORT.md
VersionInfoDescription=Borrow Space Setup
VersionInfoProductName=Borrow Space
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
UninstallDisplayIcon={app}\Borrow Space.exe
UninstallDisplayName=Borrow Space
; Never request that a running transfer be closed automatically.
CloseApplications=no
RestartApplications=no

[Files]
Source: "{#Payload}\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{userprograms}\Borrow Space"; Filename: "{app}\Borrow Space.exe"; WorkingDir: "{app}"; Flags: uninsneveruninstall; Check: not FileExists(ExpandConstant('{userprograms}\Borrow Space.lnk'))

[Run]
Filename: "{app}\Borrow Space.exe"; Description: "Open Borrow Space"; Flags: nowait postinstall skipifsilent

[Code]
var
  UpgradeLegacy: Boolean;

function IsLegacyInstall: Boolean;
var
  Key, Folder, Name, Release, Version: String;
begin
  Key := 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{#StableId}_is1';
  Result :=
    RegQueryStringValue(HKCU, Key, 'DisplayName', Name) and (Name = 'BorrowSpace') and
    RegQueryStringValue(HKCU, Key, 'InstallLocation', Folder) and
    (CompareText(AddBackslash(Folder), AddBackslash(ExpandConstant('{app}'))) = 0) and
    RegQueryStringValue(HKCU, Key, 'DisplayVersion', Release) and
    GetVersionNumbersString(ExpandConstant('{app}\BorrowSpace.exe'), Version) and
    (Version = Release + '.0');
end;

procedure RemoveAppShortcut(const Name: String);
var
  Path, Target, Arguments: String;
  Shell, Link: Variant;
begin
  Path := ExpandConstant('{userprograms}\') + Name + '.lnk';
  if not FileExists(Path) then Exit;
  try
    Shell := CreateOleObject('WScript.Shell');
    Link := Shell.CreateShortcut(Path);
    Target := Link.TargetPath;
    Arguments := Link.Arguments;
    if (CompareText(Target, ExpandConstant('{app}\') + Name + '.exe') = 0) and
       (Arguments = '') then
      DeleteFile(Path);
  except
    Log('Leaving an unreadable Start menu shortcut in place.');
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  { Read the previous registration before Setup updates it. }
  if CurStep = ssInstall then
    UpgradeLegacy := IsLegacyInstall;
  if (CurStep = ssPostInstall) and UpgradeLegacy then begin
    RemoveAppShortcut('BorrowSpace');
    if not DeleteFile(ExpandConstant('{app}\BorrowSpace.exe')) then
      Log('Could not remove the previous executable.');
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
    RemoveAppShortcut('Borrow Space');
end;
