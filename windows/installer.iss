#define Build GetEnv("CCM_BUILD")
#define Version "11.2.0"
[Setup]
AppId=Kiwunaka.CodexCCM
AppName=Codex Context Manager
AppVersion={#Version}
AppPublisher=Kiwunaka
AppPublisherURL=https://github.com/Kiwunaka/codex-context-manager
AppSupportURL=https://github.com/Kiwunaka/codex-context-manager/issues
DefaultDirName={localappdata}\Programs\CodexCCM
DefaultGroupName=Codex Context Manager
PrivilegesRequired=lowest
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
MinVersion=10.0.19041
DisableWelcomePage=yes
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
DisableFinishedPage=yes
AllowNoIcons=yes
ShowLanguageDialog=no
UsePreviousLanguage=no
CloseApplications=no
RestartApplications=no
SetupIconFile={#Build}\ccm.ico
UninstallDisplayIcon={app}\tools\CCM.exe
OutputDir={#Build}\release
OutputBaseFilename=CCM-Setup-x64
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
VersionInfoDescription=Codex Context Manager for Windows
VersionInfoVersion={#Version}.0

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"

[Files]
Source: "{#Build}\target\debug\codex.exe"; DestDir: "{app}\engine"; Flags: ignoreversion
Source: "{#Build}\dist\tools\*"; DestDir: "{app}\tools"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#Build}\RUST-NOTICES.txt"; DestDir: "{app}\licenses"; Flags: ignoreversion
Source: "{#Build}\PYTHON-NOTICES.txt"; DestDir: "{app}\licenses"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\NOTICE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\docs\windows.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{userdesktop}\Codex + CCM"; Filename: "{app}\tools\CCM.exe"; WorkingDir: "{app}\tools"; Check: not WizardNoIcons
Name: "{userdesktop}\CCM Stats"; Filename: "{app}\tools\CCM.exe"; Parameters: "--stats"; WorkingDir: "{app}\tools"; Check: not WizardNoIcons
Name: "{group}\Codex + CCM"; Filename: "{app}\tools\CCM.exe"; WorkingDir: "{app}\tools"; Check: not WizardNoIcons
Name: "{group}\CCM Stats"; Filename: "{app}\tools\CCM.exe"; Parameters: "--stats"; WorkingDir: "{app}\tools"; Check: not WizardNoIcons
Name: "{group}\{cm:UninstallProgram,Codex Context Manager}"; Filename: "{uninstallexe}"

[Run]
Filename: "{app}\tools\CCM.exe"; WorkingDir: "{app}\tools"; Flags: nowait skipifsilent

[UninstallDelete]
Type: files; Name: "{app}\engine\codex-code-mode-host.exe"
Type: files; Name: "{app}\engine\codex-command-runner.exe"
Type: files; Name: "{app}\engine\codex-windows-sandbox-service.exe"
Type: files; Name: "{app}\engine\codex-windows-sandbox-setup.exe"
Type: files; Name: "{app}\engine\rg.exe"
Type: dirifempty; Name: "{app}\engine"

[Code]
function InitializeSetup(): Boolean;
var
  Code: Integer;
begin
  Result := Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
    '-NoLogo -NoProfile -NonInteractive -Command "if (!(Get-AppxPackage -Name OpenAI.Codex)) {exit 1}"',
    '', SW_HIDE, ewWaitUntilTerminated, Code) and (Code = 0);
  if not Result then
  begin
    if ActiveLanguage = 'ru' then
      SuppressibleMsgBox('Сначала установите Codex Desktop из Microsoft Store и запустите его один раз.', mbError, MB_OK, IDOK)
    else
      SuppressibleMsgBox('Install Codex Desktop from Microsoft Store and run it once before installing CCM.', mbError, MB_OK, IDOK);
  end;
end;
