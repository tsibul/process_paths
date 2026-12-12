; Inno Setup script of the Windows installer of Measure Twice.
;
; Built by the workflow after packaging/build.py, which makes dist\measure_twice and the icon:
;   ISCC /DAppVersion=<version> packaging\measure_twice.iss
; The result is dist\measure_twice-<version>-windows-x86_64-setup.exe.
;
; The program goes into the folder of the user (no administrator rights), with a Start menu
; entry, an optional desktop shortcut and an entry in "Apps" to uninstall it. The data of
; the user are in %APPDATA% and are not touched by the uninstall.

#ifndef AppVersion
  #error Pass the version: ISCC /DAppVersion=0.1.2 packaging\measure_twice.iss
#endif

#define AppName "Measure Twice"
#define AppExe "measure_twice.exe"

[Setup]
; Keep this id: it makes a new setup replace the old install instead of adding a second one.
AppId={{7E50E739-E84C-4BB9-AC94-F41BF706CAFB}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Ilia Tsigelnitskii
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile=..\LICENSE
SetupIconFile=..\build\icon\measure_twice.ico
UninstallDisplayIcon={app}\{#AppExe}
OutputDir=..\dist
OutputBaseFilename=measure_twice-{#AppVersion}-windows-x86_64-setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\measure_twice\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
