#define AppName "NES Video Converter"
#define AppVersion "1.0"
[Setup]
AppId=NESVideoConverter.Sonic1908
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={autopf}\NES Video Converter
DefaultGroupName={#AppName}
PrivilegesRequired=lowest
OutputDir=dist
OutputBaseFilename=NESVideoConverter-v1.0-Setup
Compression=lzma2
SolidCompression=yes
SetupIconFile=app.ico
UninstallDisplayIcon={app}\NESVideoConverter-v1.0.exe
[Files]
Source: "dist\NESVideoConverter-v1.0.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "readme.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "README_ES.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "NOTICE.txt"; DestDir: "{app}"; Flags: ignoreversion
[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked
[Icons]
Name: "{group}\NES Video Converter"; Filename: "{app}\NESVideoConverter-v1.0.exe"
Name: "{autodesktop}\NES Video Converter"; Filename: "{app}\NESVideoConverter-v1.0.exe"; Tasks: desktopicon
[Run]
Filename: "{app}\NESVideoConverter-v1.0.exe"; Description: "Launch NES Video Converter"; Flags: nowait postinstall skipifsilent
