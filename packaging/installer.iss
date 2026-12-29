; Inno Setup recipe. packaging/build.py gives Version, Source, Output and Art.
#define Name "CC4VI Converter"

[Setup]
AppId={{7B0E2B0C-5C0F-4B7E-9C57-CC4F1C0A6E21}
AppName={#Name}
AppVersion={#Version}
AppVerName={#Name} {#Version}
AppPublisher={#Name} contributors
VersionInfoVersion={#Version}
; For the current user, without administrator rights; the first page lets you choose all users.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog commandline
DefaultDirName={autopf}\{#Name}
DisableDirPage=no
DisableProgramGroupPage=yes
DefaultGroupName={#Name}
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
; The program holds this name while it is open: Setup asks to close it before updating or uninstalling.
AppMutex=CC4VI.Converter
LicenseFile={#Source}\LICENSE.txt
SetupIconFile=..\cc4vi\resources\brand\icon.ico
UninstallDisplayIcon={app}\{#Name}.exe
WizardStyle=modern
WizardImageFile={#Art}\large.bmp
WizardSmallImageFile={#Art}\small.bmp
Compression=lzma2
SolidCompression=yes
OutputDir={#Output}
OutputBaseFilename={#Name} Setup

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[CustomMessages]
en.DeleteLibrary=Do you also want to delete your library (imported garments, fits, settings and backups of your saves)?%n%n%1%n%nChoose No to keep it for a later installation.
es.DeleteLibrary=¿Quieres borrar también tu biblioteca (prendas importadas, ajustes, configuración y copias de tus partidas)?%n%n%1%n%nElige No para conservarla para otra instalación.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; The parts of the previous version. The library is never here.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#Source}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#Name}"; Filename: "{app}\{#Name}.exe"
Name: "{autodesktop}\{#Name}"; Filename: "{app}\{#Name}.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\{#Name}.exe"; Description: "{cm:LaunchProgram,{#Name}}"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Library: String;
begin
  { Kept unless the user says otherwise. One in a folder of the user's choice is never deleted. }
  Library := ExpandConstant('{localappdata}\{#Name}\data');
  if (CurUninstallStep = usPostUninstall) and not UninstallSilent and DirExists(Library) then
    if MsgBox(FmtMessage(CustomMessage('DeleteLibrary'), [Library]), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      DelTree(Library, True, True, True);
end;
