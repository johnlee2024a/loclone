[Setup]
AppName=LocClone
AppVersion=1.0
AppPublisher=John
DefaultDirName={localappdata}\Programs\LocClone
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputBaseFilename=LocClone-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; Flags: unchecked
[Files]
Source: "dist\LocClone\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
[Icons]
Name: "{autoprograms}\LocClone"; Filename: "{app}\LocClone.exe"
Name: "{autodesktop}\LocClone"; Filename: "{app}\LocClone.exe"; Tasks: desktopicon
[Run]
Filename: "{app}\LocClone.exe"; Description: "立即启动 LocClone"; Flags: nowait postinstall skipifsilent
