#ifndef MyAppVersion
  #define MyAppVersion "1.0.0"
#endif

[Setup]
AppId={{5C5A3B2E-8F44-4F0B-9A6D-7E5D3A9C1B20}
AppName=Examsaver
AppVersion={#MyAppVersion}
AppVerName=Examsaver {#MyAppVersion}
AppPublisher=Examsaver
DefaultDirName={localappdata}\Programs\Examsaver
DefaultGroupName=Examsaver
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\..\release
OutputBaseFilename=Examsaver-{#MyAppVersion}-windows-x64-setup
SetupIconFile=..\assets\examsaver.ico
UninstallDisplayIcon={app}\Examsaver.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile=..\..\LICENSE

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
Source: "..\..\dist\Examsaver\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Examsaver"; Filename: "{app}\Examsaver.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\Examsaver"; Filename: "{app}\Examsaver.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional icons:"; Flags: unchecked

[Run]
Filename: "{app}\Examsaver.exe"; Description: "Launch Examsaver"; Flags: nowait postinstall skipifsilent
