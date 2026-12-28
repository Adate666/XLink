; Installateur XLink - compiler avec Inno Setup 6 ou 7 (build.bat le fait)
#define AppVersion "10.2"

[Setup]
AppId={{7C1E9A52-3B6D-4F0E-9A2B-58D4C1F7E3A9}
AppName=XLink
AppVersion={#AppVersion}
AppPublisher=Kash
DefaultDirName={autopf}\XLink
DisableProgramGroupPage=yes
; installation pour l'utilisateur courant : pas besoin des droits administrateur
PrivilegesRequired=lowest
OutputDir=dist
OutputBaseFilename=XLink-Setup
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\XLink.exe
UninstallDisplayName=XLink
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
AppMutex=XLinkRunning

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
fr.RemoveData=Supprimer aussi les réglages et l'historique de XLink ?%n(Vos dossiers partagés ne sont pas touchés.)
en.RemoveData=Also delete XLink settings and history?%n(Your shared folders are not touched.)

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "dist\XLink.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\XLink"; Filename: "{app}\XLink.exe"; AppUserModelID: "KashTech.XLink"
Name: "{autodesktop}\XLink"; Filename: "{app}\XLink.exe"; AppUserModelID: "KashTech.XLink"; Tasks: desktopicon

[Run]
Filename: "{app}\XLink.exe"; Description: "{cm:LaunchProgram,XLink}"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
  begin
    { menu clic droit ajouté par l'application }
    RegDeleteKeyIncludingSubkeys(HKCU, 'Software\Classes\Directory\shell\XLink');
    RegDeleteKeyIncludingSubkeys(HKCU, 'Software\Classes\Directory\Background\shell\XLink');
    if SuppressibleMsgBox(CustomMessage('RemoveData'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
      DelTree(ExpandConstant('{localappdata}\XLink'), True, True, True);
  end;
end;
