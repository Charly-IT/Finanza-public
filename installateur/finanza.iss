; Installateur Windows de Finanza (Inno Setup 6, gratuit). Fabriqué par GitHub Actions : voir .github/workflows/release.yml
; Contenu attendu dans build\ : python\ (Python embarqué, son ._pth et Lib\site-packages) et app\finanza\ (le code).
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{3D36CE12-19CA-49DB-A10A-BB905A5A6891}
AppName=Finanza
AppVersion={#AppVersion}
AppVerName=Finanza {#AppVersion}
AppPublisher=Les contributeurs de Finanza
AppPublisherURL=https://github.com/Charly-IT/Finanza-public
DefaultDirName={autopf}\Finanza
DefaultGroupName=Finanza
DisableDirPage=no
DisableProgramGroupPage=yes
UsePreviousAppDir=yes
; Installation pour soi seul (sans droits administrateur) ou pour tout le PC : au choix
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist
OutputBaseFilename=Finanza-Setup-{#AppVersion}
SetupIconFile=finanza.ico
UninstallDisplayIcon={app}\Finanza.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=force
RestartApplications=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "Créer une icône sur le Bureau"; GroupDescription: "Raccourcis :"
Name: "startup"; Description: "Démarrer Finanza avec Windows (en arrière-plan)"; GroupDescription: "Démarrage :"; Flags: unchecked

[InstallDelete]
; le code est remplacé en entier à chaque mise à jour (les données, elles, sont ailleurs et ne sont jamais touchées)
Type: filesandordirs; Name: "{app}\app"

[Files]
Source: "..\build\python\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\build\python\pythonw.exe"; DestDir: "{app}"; DestName: "Finanza.exe"; Flags: ignoreversion
Source: "..\build\app\*"; DestDir: "{app}\app"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "finanza.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Finanza"; Filename: "{app}\Finanza.exe"; Parameters: "-m finanza.lanceur"; WorkingDir: "{app}"; IconFilename: "{app}\finanza.ico"
Name: "{autodesktop}\Finanza"; Filename: "{app}\Finanza.exe"; Parameters: "-m finanza.lanceur"; WorkingDir: "{app}"; IconFilename: "{app}\finanza.ico"; Tasks: desktopicon
Name: "{userstartup}\Finanza"; Filename: "{app}\Finanza.exe"; Parameters: "-m finanza.lanceur --sans-navigateur"; WorkingDir: "{app}"; IconFilename: "{app}\finanza.ico"; Tasks: startup

[Run]
Filename: "{app}\Finanza.exe"; Parameters: "-m finanza.lanceur"; WorkingDir: "{app}"; Description: "Ouvrir Finanza"; Flags: nowait postinstall skipifsilent
; après une mise à jour lancée depuis l'app (installation silencieuse), Finanza redémarre tout seul
Filename: "{app}\Finanza.exe"; Parameters: "-m finanza.lanceur"; WorkingDir: "{app}"; Flags: nowait; Check: WizardSilent

[UninstallRun]
; ne ferme que le Finanza de ce dossier (un autre programme du même nom n'est pas touché)
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -Command ""Get-Process Finanza -ErrorAction SilentlyContinue | Where-Object {{ $_.Path -like '{app}\*' } | Stop-Process -Force"""; Flags: runhidden; RunOnceId: "StopFinanza"

[UninstallDelete]
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\Lib"
