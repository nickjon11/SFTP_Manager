#include "version.iss"
[Setup]
AppId=SFTPManager.JonathanLachman
AppName=SFTP Manager
AppVersion={#AppVersion}
AppPublisher=Jonathan Lachman
DefaultDirName={autopf}\SFTP Manager
DefaultGroupName=SFTP Manager
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\release
OutputBaseFilename=SFTP_Manager_v{#AppVersion}_Windows_x64_Setup
VersionInfoVersion={#AppVersion}
UsePreviousAppDir=yes
UsePreviousPrivileges=yes
SetupIconFile=..\app_source\sftp_manager\assets\app.ico
UninstallDisplayIcon={app}\SFTP Manager.exe
WizardStyle=modern
WizardImageFile=sidebar.bmp
Compression=lzma2
SolidCompression=yes
CloseApplications=yes
[Tasks]
Name: desktopicon; Description: "Create a desktop shortcut"; Flags: unchecked
[Files]
Source: "..\dist\SFTP Manager\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{group}\SFTP Manager"; Filename: "{app}\SFTP Manager.exe"
Name: "{autodesktop}\SFTP Manager"; Filename: "{app}\SFTP Manager.exe"; Tasks: desktopicon
[Run]
Filename: "{app}\SFTP Manager.exe"; Description: "Launch SFTP Manager"; Flags: nowait postinstall skipifsilent runasoriginaluser
[Code]
var
  Sidebar: TNewStaticText;
function InitializeSetup(): Boolean;
var
  Key, OldVersion, Prompt: String;
  OldPacked, NewPacked: Int64;
begin
  Result := True;
  Key := 'Software\Microsoft\Windows\CurrentVersion\Uninstall\SFTPManager.JonathanLachman_is1';
  { HKA matches the selected installation scope. Inno reuses the previous
    application directory. Never copy HKCU data from an elevated account. }
  if not RegKeyExists(HKA, Key) then
    Exit;
  if not RegQueryStringValue(HKA, Key, 'DisplayVersion', OldVersion) then
    OldVersion := 'unknown';
  if StrToVersion(OldVersion, OldPacked) and StrToVersion('{#AppVersion}', NewPacked) then
  begin
    if ComparePackedVersion(OldPacked, NewPacked) > 0 then
    begin
      SuppressibleMsgBox('A newer SFTP Manager version is already installed. Setup will exit.', mbError, MB_OK, IDOK);
      Result := False;
      Exit;
    end;
  end;
  if OldVersion = '{#AppVersion}' then
    Prompt := 'SFTP Manager v{#AppVersion} is already installed. Reinstall it?'
  else
    Prompt := 'SFTP Manager v' + OldVersion + ' is installed. Upgrade to v{#AppVersion}?';
  if not WizardSilent then
    Result := MsgBox(Prompt + #13#10#13#10 +
      'Setup will replace application files and keep saved servers, preferences and history for each Windows account.' + #13#10#13#10 +
      'Choose No to leave the current installation unchanged.',
      mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES;
end;

procedure InitializeWizard();
begin
  WizardForm.MainPanel.Color := $00800039;
  WizardForm.PageNameLabel.Font.Color := clWhite;
  WizardForm.PageDescriptionLabel.Font.Color := clWhite;
  Sidebar := TNewStaticText.Create(WizardForm);
  Sidebar.Parent := WizardForm.WelcomePage;
  Sidebar.Left := WizardForm.WizardBitmapImage.Left + ScaleX(8);
  Sidebar.Top := WizardForm.WizardBitmapImage.Top + ScaleY(20);
  Sidebar.Width := ScaleX(145);
  Sidebar.Height := ScaleY(230);
  Sidebar.AutoSize := False;
  Sidebar.Font.Color := clWhite;
  Sidebar.Font.Size := 10;
  Sidebar.Caption := 'SFTP Manager' + #13#10 + 'Installation Wizard' + #13#10#13#10 + 'Welcome' + #13#10 + 'Installation location' + #13#10 + 'System integration' + #13#10 + 'Ready to install' + #13#10 + 'Complete' + #13#10#13#10 + 'Jonathan Lachman' + #13#10 + 'Version {#AppVersion}';
  Sidebar.BringToFront;
end;
