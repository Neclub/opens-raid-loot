; Inno Setup script for Opens Raid Loot.
; Built by build_exe.bat, which passes the version:  ISCC /DMyAppVersion=1.0.2 OpensRaidLoot.iss
; Packages the one-folder PyInstaller output in ..\build\app\OpensRaidLoot\ and writes
; only the finished installer to ..\dist\.

#ifndef MyAppVersion
  #define MyAppVersion "0.0.0"
#endif
#define MyAppName "Opens Raid Loot"
#define MyAppExe "OpensRaidLoot.exe"
#define MyAppUrl "https://github.com/Neclub/opens-raid-loot"

[Setup]
; Keep AppId the same forever, or updates will install side by side.
AppId={{42D8BC6A-B1D6-4C19-A391-D568D476B76D}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher=Neclub
AppPublisherURL={#MyAppUrl}
AppSupportURL={#MyAppUrl}
AppUpdatesURL={#MyAppUrl}/releases
VersionInfoVersion={#MyAppVersion}
; Per-user install: no admin prompt, so the in-app updater can run silently.
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=OpensRaidLoot-Setup-{#MyAppVersion}
SetupIconFile=..\assets\opens_raid_loot_icon.ico
UninstallDisplayIcon={app}\{#MyAppExe}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; Clear the previous version's libraries so stale DLLs never linger after an update.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\build\app\OpensRaidLoot\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; Tasks: desktopicon

[Run]
; No skipifsilent: after a silent in-app update the app is relaunched automatically.
Filename: "{app}\{#MyAppExe}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall
