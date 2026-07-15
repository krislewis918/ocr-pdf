#define AppName "OCR PDF"
#define AppVersion "1.2.0"
#define AppExeName "OCR PDF.exe"

[Setup]
AppId={{A6A04591-9C78-4EED-B0B4-58A472BCE1E7}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=OCR PDF
DefaultDirName={autopf}\OCR PDF
DefaultGroupName=OCR PDF
DisableDirPage=no
DisableProgramGroupPage=yes
UsePreviousAppDir=yes
AllowNoIcons=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog commandline
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\release
OutputBaseFilename=OCR-PDF-Setup-{#AppVersion}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
SetupLogging=yes
Uninstallable=yes
UninstallDisplayName={#AppName}
UninstallDisplayIcon={app}\{#AppExeName}
VersionInfoVersion={#AppVersion}.0
VersionInfoProductName={#AppName}
VersionInfoProductVersion={#AppVersion}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "..\dist\OCR PDF\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\OCR PDF"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"
Name: "{autodesktop}\OCR PDF"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Launch OCR PDF"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataRoot: string;
  MarkerPath: string;
  Choice: Integer;
begin
  if CurUninstallStep <> usPostUninstall then
    Exit;

  if not RegQueryStringValue(HKCU, 'Software\OCR PDF', 'DataRoot', DataRoot) then
    DataRoot := '';

  Choice := SuppressibleMsgBox(
    'Delete OCR PDF settings, logs, temporary files, and saved job progress?' + #13#10 + #13#10 +
    'Source PDFs and output PDFs are never deleted.',
    mbConfirmation, MB_YESNO, IDNO);

  if Choice = IDYES then
  begin
    if DataRoot <> '' then
    begin
      MarkerPath := AddBackslash(DataRoot) + '.ocr-pdf-data';
      if FileExists(MarkerPath) then
      begin
        DelTree(AddBackslash(DataRoot) + 'jobs', True, True, True);
        DelTree(AddBackslash(DataRoot) + 'logs', True, True, True);
        DeleteFile(MarkerPath);
      end;
    end;
    DelTree(ExpandConstant('{localappdata}\OCRPDFApp'), True, True, True);
    RegDeleteKeyIncludingSubkeys(HKCU, 'Software\OCR PDF');
  end;
end;
