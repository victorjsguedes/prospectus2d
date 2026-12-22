#define DisplayName "Prospectus2D"
#define FolderName "Prospectus2D"

[Setup]
; Keep the original internal ID so Windows updates the existing registration.
AppId=Prospectus2D.GPLv3
AppName={#DisplayName}
AppVersion={#Version}
AppPublisher=Prospectus2D
DefaultDirName={autopf}\{#FolderName}
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
UsePreviousPrivileges=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes
DisableWelcomePage=no
DisableFinishedPage=no
UninstallDisplayName={#DisplayName}
VersionInfoCompany=Prospectus2D
VersionInfoVersion={#Version}
SetupIconFile={#Icon}
UninstallDisplayIcon={app}\Prospectus2D.exe
LicenseFile={#Dist}\LICENSE
WizardStyle=modern
WizardImageFile=wizard.png
WizardSmallImageFile=wizard-small.png
OutputBaseFilename={#Stem}-Setup
Compression=lzma2
SolidCompression=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#Dist}\{#Stem}.exe"; DestDir: "{app}"; DestName: "Prospectus2D.exe"; Flags: ignoreversion
Source: "{#Dist}\*"; Excludes: "{#Stem}.exe"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
Type: files; Name: "{autoprograms}\Prospectus2D (GPLv3).lnk"
Type: files; Name: "{autodesktop}\Prospectus2D (GPLv3).lnk"

[Icons]
Name: "{autoprograms}\{#DisplayName}"; Filename: "{app}\Prospectus2D.exe"; WorkingDir: "{userdocs}"
Name: "{autodesktop}\{#DisplayName}"; Filename: "{app}\Prospectus2D.exe"; WorkingDir: "{userdocs}"; Tasks: desktopicon

[Run]
Filename: "{app}\Prospectus2D.exe"; Description: "Launch {#DisplayName}"; WorkingDir: "{userdocs}"; Flags: postinstall nowait skipifsilent runasoriginaluser
