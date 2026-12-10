#define AppVersion "0.9.9.9"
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
OutputBaseFilename=SFTP_Manager_v0.9.9.9_Windows_x64_Setup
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
  Sidebar.Caption := 'SFTP Manager' + #13#10 + 'Installation Wizard' + #13#10#13#10 + 'Welcome' + #13#10 + 'Installation location' + #13#10 + 'System integration' + #13#10 + 'Ready to install' + #13#10 + 'Complete' + #13#10#13#10 + 'Jonathan Lachman' + #13#10 + 'Version 0.9.9.9';
  Sidebar.BringToFront;
end;
