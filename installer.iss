; Inno Setup script for RBI & Banking Descriptive Coach
; Compile with: ISCC.exe installer.iss

#define MyAppName "RBI & Banking Descriptive Coach"
#ifndef MyAppVersion
  #define MyAppVersion "0.1.0"
#endif
#define MyAppPublisher "Rishi8860"
#define MyAppURL "https://github.com/Rishi8860/BankingDescriptive"
#define MyAppExeName "BankingDescriptiveCoach.exe"

[Setup]
AppId={{B7E4A2D1-3F5C-4E8A-9D2B-1A6C8F0E5B3D}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=installer_output
OutputBaseFilename=BankingDescriptiveCoach-Setup-{#MyAppVersion}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\{#MyAppExeName}
#if FileExists("rbi_descriptive_coach\assets\icon.ico")
SetupIconFile=rbi_descriptive_coach\assets\icon.ico
#endif

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "dist\BankingDescriptiveCoach\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "verify_apikey.ps1"; DestDir: "{tmp}"; Flags: dontcopy

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[Code]
var
  ApiKeyPage: TInputQueryWizardPage;
  VerifiedApiKey: String;

procedure InitializeWizard();
begin
  ApiKeyPage := CreateInputQueryPage(wpWelcome,
    'Connect Google Gemini',
    'Your Gemini API key powers question generation and answer evaluation.',
    'Enter your Gemini API key below. Setup verifies it before continuing. ' +
    'The key is stored securely in Windows Credential Manager when the app first launches. ' +
    'You can leave this empty and add the key later in the app''s Settings page.');
  ApiKeyPage.Add('Gemini API key (optional):', True);
  VerifiedApiKey := '';
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Key, Params, PSFile: String;
  ResultCode: Integer;
begin
  Result := True;
  if CurPageID = ApiKeyPage.ID then
  begin
    Key := Trim(ApiKeyPage.Values[0]);
    if Key = '' then
    begin
      { Skipping is allowed: the app will ask for the key in Settings on first launch. }
      exit;
    end;
    ExtractTemporaryFile('verify_apikey.ps1');
    PSFile := ExpandConstant('{tmp}\verify_apikey.ps1');
    Params := '-NoProfile -ExecutionPolicy Bypass -File "' + PSFile + '" -Key "' + Key + '"';
    WizardForm.StatusLabel.Caption := 'Verifying your Gemini API key with Google...';
    WizardForm.Update;
    if Exec('powershell.exe', Params, '', SW_HIDE, ewWaitUntilTerminated, ResultCode) and (ResultCode = 0) then
    begin
      VerifiedApiKey := Key;
      WizardForm.StatusLabel.Caption := 'API key verified.';
      Result := True;
    end
    else
    begin
      WizardForm.StatusLabel.Caption := '';
      if MsgBox('The Gemini API key could not be verified. Check the key and your internet connection.'
        + #13#10#13#10
        + 'Click Yes to continue installation anyway (you can fix the key later in Settings), or No to go back and re-enter it.',
        mbError, MB_YESNO) = IDYES then
      begin
        VerifiedApiKey := '';
        Result := True;
      end
      else
        Result := False;
    end;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssPostInstall) and (VerifiedApiKey <> '') then
  begin
    { The app imports this value into Windows Credential Manager on first launch and deletes it here. }
    RegWriteStringValue(HKCU, 'Software\BankingDescriptiveCoach', 'PendingApiKey', VerifiedApiKey);
  end;
end;
