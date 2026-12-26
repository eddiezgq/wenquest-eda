; 问渠电子安装向导（Inno Setup 6）。ISCC /DSrc=<拼好的文件夹> /DAppVersion=<版本> /O<输出文件夹> wqeda.iss
; 不关联 .kicad_pcb 等文件，不碰电脑上官方的 KiCad。
[Setup]
AppId={{3B7D1F52-8E0A-4C57-9A44-2D6C0E51B7A9}
AppName=问渠电子
AppVerName=问渠电子 {#AppVersion}（测试版）
AppVersion={#AppVersion}
AppPublisher=WenQuest 问渠
AppPublisherURL=https://wenquestrobotics.com/download
DefaultDirName={autopf}\WenQuestEDA
DefaultGroupName=问渠电子
DisableProgramGroupPage=yes
OutputBaseFilename=WenQuestEDA-{#AppVersion}-Setup
Compression=lzma2/max
SolidCompression=yes
LZMANumBlockThreads=4
LZMAUseSeparateProcess=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
PrivilegesRequiredOverridesAllowed=dialog
WizardStyle=modern
ShowLanguageDialog=yes
CloseApplications=yes
SetupIconFile=..\branding\resources\bitmaps_png\icons\icon_kicad.ico
UninstallDisplayIcon={app}\bin\kicad.exe
[Languages]
Name: "zh"; MessagesFile: "ChineseSimplified.isl"; LicenseFile: "license-zh.txt"
Name: "en"; MessagesFile: "compiler:Default.isl"; LicenseFile: "license-en.txt"
[Files]
Source: "{#Src}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "license-zh.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "license-en.txt"; DestDir: "{app}"; Flags: ignoreversion
[InstallDelete]
; 装新版前先清掉旧程序，免得新旧混在一起；用户的设置、草稿、器件库都不在这里
Type: filesandordirs; Name: "{app}\bin"
Type: filesandordirs; Name: "{app}\wenquest"
Type: filesandordirs; Name: "{app}\share"
[UninstallDelete]
Type: filesandordirs; Name: "{app}\bin"
Type: filesandordirs; Name: "{app}\wenquest"
Type: filesandordirs; Name: "{app}\share"
[Icons]
Name: "{group}\问渠电子"; Filename: "{app}\bin\kicad.exe"; WorkingDir: "{userdocs}"
Name: "{autodesktop}\问渠电子"; Filename: "{app}\bin\kicad.exe"; WorkingDir: "{userdocs}"
Name: "{group}\卸载问渠电子"; Filename: "{uninstallexe}"
[Run]
Filename: "{app}\bin\kicad.exe"; Description: "启动问渠电子 / Launch WenQuest Electronics"; Flags: postinstall nowait skipifsilent
