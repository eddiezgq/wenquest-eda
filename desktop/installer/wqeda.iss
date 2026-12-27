; 问渠电子安装向导（Inno Setup 6）。ISCC /DSrc=<拼好的文件夹> /DAppVersion=<版本> /O<输出文件夹> wqeda.iss
; 不关联 .kicad_pcb 等文件，不碰电脑上官方的 KiCad。
#ifndef Suffix
  #define Suffix ""
#endif
[Setup]
AppId={{3B7D1F52-8E0A-4C57-9A44-2D6C0E51B7A9}
AppName=问渠电子 WenQuest Electronics
AppVerName=问渠电子 WenQuest Electronics {#AppVersion} beta
UninstallDisplayName={cm:Title} {#AppVersion}
AppVersion={#AppVersion}
AppPublisher=WenQuest 问渠
AppPublisherURL=https://wenquestrobotics.com/download
DefaultDirName={autopf}\WenQuestEDA
DefaultGroupName={cm:Title}
DisableProgramGroupPage=yes
OutputBaseFilename=WenQuestEDA-{#AppVersion}{#Suffix}-Setup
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
[CustomMessages]
zh.Title=问渠电子
en.Title=WenQuest Electronics
zh.Library=问渠电子建库命令
en.Library=WenQuest Electronics part library
zh.Help=帮助
en.Help=Help
zh.Remove=卸载问渠电子
en.Remove=Uninstall WenQuest Electronics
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
Name: "{group}\{cm:Title}"; Filename: "{app}\bin\kicad.exe"; WorkingDir: "{userdocs}"
Name: "{autodesktop}\{cm:Title}"; Filename: "{app}\bin\kicad.exe"; WorkingDir: "{userdocs}"
Name: "{group}\{cm:Library}"; Filename: "{cmd}"; Parameters: "/k ""{app}\wenquest\desktop\library-shell.cmd"""; WorkingDir: "{userdocs}"; IconFilename: "{app}\bin\kicad.exe"
Name: "{group}\{cm:Help}"; Filename: "{app}\wenquest\desktop\help\{language}\index.html"
Name: "{group}\{cm:Remove}"; Filename: "{uninstallexe}"
[Run]
Filename: "{app}\bin\kicad.exe"; Description: "启动问渠电子 / Launch WenQuest Electronics"; Flags: postinstall nowait skipifsilent
