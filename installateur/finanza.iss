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
DisableReadyPage=yes
DisableWelcomePage=no
UsePreviousAppDir=yes
; Installation pour soi seul : aucune demande de droits administrateur
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=Finanza-Setup-{#AppVersion}
SetupIconFile=finanza.ico
UninstallDisplayIcon={app}\Finanza.exe
Compression=lzma2/max
SolidCompression=yes
; Habillage aux couleurs de Finanza (thème Améthyste), toujours en sombre
WizardStyle=modern dark windows11 hidebevels
WizardBackColor=#0e0d11
WizardBackImageFile=images\fond.png
WizardImageFile=images\panneau.png
WizardSmallImageFile=images\logo.png
WizardSizePercent=110
CloseApplications=force
RestartApplications=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[Messages]
SetupWindowTitle=Installer Finanza
WelcomeLabel1=Bienvenue
WelcomeLabel2=Finanza {#AppVersion} va s'installer sur ce PC.%n%nTes données restent sur ton ordinateur. Rien n'est envoyé ailleurs.
WizardSelectDir=Emplacement
SelectDirDesc=
SelectDirLabel3=Finanza sera installé dans ce dossier.
SelectDirBrowseLabel=Pour choisir un autre dossier, clique sur Parcourir.
DiskSpaceMBLabel=Place nécessaire : [mb] Mo.
WizardSelectTasks=Options
SelectTasksDesc=
SelectTasksLabel2=
WizardInstalling=Installation
InstallingLabel=
FinishedHeadingLabel=C'est prêt
FinishedLabelNoIcons=Finanza est installé.
FinishedLabel=Finanza est installé.
ClickFinish=
ClickNext=
ButtonNext=&Suivant
ButtonInstall=&Installer
ButtonFinish=&Terminer
ButtonCancel=Annuler
ButtonBack=< &Retour

[Tasks]
Name: "desktopicon"; Description: "Icône sur le Bureau"
Name: "startup"; Description: "Lancer Finanza au démarrage de Windows"; Flags: unchecked

[InstallDelete]
; le code est remplacé en entier à chaque mise à jour (les données, elles, sont ailleurs et ne sont jamais touchées)
Type: filesandordirs; Name: "{app}\app"

[Files]
Source: "..\build\python\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\build\python\pythonw.exe"; DestDir: "{app}"; DestName: "Finanza.exe"; Flags: ignoreversion
Source: "..\build\app\*"; DestDir: "{app}\app"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "finanza.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Finanza"; Filename: "{app}\Finanza.exe"; Parameters: "-m finanza.lanceur"; WorkingDir: "{app}"; IconFilename: "{app}\finanza.ico"; AppUserModelID: "Finanza.Finanza"
Name: "{autodesktop}\Finanza"; Filename: "{app}\Finanza.exe"; Parameters: "-m finanza.lanceur"; WorkingDir: "{app}"; IconFilename: "{app}\finanza.ico"; AppUserModelID: "Finanza.Finanza"; Tasks: desktopicon
Name: "{userstartup}\Finanza"; Filename: "{app}\Finanza.exe"; Parameters: "-m finanza.lanceur --arriere-plan"; WorkingDir: "{app}"; IconFilename: "{app}\finanza.ico"; Tasks: startup

[Run]
Filename: "{app}\Finanza.exe"; Parameters: "-m finanza.lanceur"; WorkingDir: "{app}"; Description: "Ouvrir Finanza"; Flags: nowait postinstall skipifsilent
; après une mise à jour lancée depuis l'app (installation silencieuse), Finanza redémarre tout seul
Filename: "{app}\Finanza.exe"; Parameters: "-m finanza.lanceur"; WorkingDir: "{app}"; Flags: nowait; Check: WizardSilent

[UninstallRun]
; ne ferme que le Finanza de ce dossier (un autre programme du même nom n'est pas touché)
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -Command ""Get-Process Finanza -ErrorAction SilentlyContinue | Where-Object {{ $_.Path -like '{app}\*' } | Stop-Process -Force"""; Flags: runhidden; RunOnceId: "StopFinanza"

[UninstallDelete]
Type: filesandordirs; Name: "{app}\__pycache__"
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\Lib"

[Code]
// La page Options est la dernière avant l'installation : son bouton dit « Installer »
procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = wpSelectTasks then
    WizardForm.NextButton.Caption := SetupMessage(msgButtonInstall);
end;
