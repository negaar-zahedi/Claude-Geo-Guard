; Per-user installer: no administrator rights, no Windows service.
#define MyAppName "Claude Guard"
#define MyAppPublisher "Claude Guard"
#define MyAppExeName "ClaudeGuard.exe"
#ifndef MyAppVersion
  #define MyAppVersion "0.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\..\dist\ClaudeGuard"
#endif

[Setup]
AppId={{3EC26D59-EAAE-4BDD-8880-97EB4AE53A9A}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\Claude Guard
DefaultGroupName=Claude Guard
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\..\dist-installer
OutputBaseFilename=Claude-Guard-Setup-{#MyAppVersion}-x64
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=no

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "ClaudeGuard.vbs"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Claude Guard"; Filename: "{sys}\wscript.exe"; Parameters: "//B //Nologo ""{app}\ClaudeGuard.vbs"""; IconFilename: "{app}\{#MyAppExeName}"
Name: "{group}\Uninstall Claude Guard"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Claude Guard"; Filename: "{sys}\wscript.exe"; Parameters: "//B //Nologo ""{app}\ClaudeGuard.vbs"""; Tasks: desktopicon; IconFilename: "{app}\{#MyAppExeName}"

[Run]
Filename: "{sys}\wscript.exe"; Parameters: "//B //Nologo ""{app}\ClaudeGuard.vbs"""; Description: "{cm:LaunchProgram,Claude Guard}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{app}\{#MyAppExeName}"; Parameters: "uninstall"; Flags: runhidden; RunOnceId: "GuardUninstall"

[UninstallDelete]
Type: filesandordirs; Name: "{app}\_internal"
