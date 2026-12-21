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
ShowLanguageDialog=yes
LanguageDetectionMethod=uilanguage

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Messages]
fr.SetupWindowTitle=Installer Finanza
fr.WelcomeLabel1=Bienvenue
fr.WelcomeLabel2=Finanza {#AppVersion} va s'installer sur ce PC.%n%nTes données restent sur ton ordinateur. Rien n'est envoyé ailleurs.
fr.WizardSelectDir=Emplacement
fr.SelectDirDesc=
fr.SelectDirLabel3=Finanza sera installé dans ce dossier.
fr.SelectDirBrowseLabel=Pour choisir un autre dossier, clique sur Parcourir.
fr.DiskSpaceMBLabel=Place nécessaire : [mb] Mo.
fr.WizardSelectTasks=Options
fr.SelectTasksDesc=
fr.SelectTasksLabel2=
fr.WizardInstalling=Installation
fr.InstallingLabel=
fr.FinishedHeadingLabel=C'est prêt
fr.FinishedLabelNoIcons=Finanza est installé.
fr.FinishedLabel=Finanza est installé.
fr.ClickFinish=
fr.ClickNext=
fr.ButtonNext=&Suivant
fr.ButtonInstall=&Installer
fr.ButtonFinish=&Terminer
fr.ButtonCancel=Annuler
fr.ButtonBack=< &Retour
en.SetupWindowTitle=Install Finanza
en.WelcomeLabel1=Welcome
en.WelcomeLabel2=Finanza {#AppVersion} will be installed on this PC.%n%nYour data stays on your computer. Nothing is sent anywhere.
en.WizardSelectDir=Location
en.SelectDirDesc=
en.SelectDirLabel3=Finanza will be installed in this folder.
en.SelectDirBrowseLabel=To choose another folder, click Browse.
en.DiskSpaceMBLabel=Space required: [mb] MB.
en.WizardSelectTasks=Options
en.SelectTasksDesc=
en.SelectTasksLabel2=
en.WizardInstalling=Installing
en.InstallingLabel=
en.FinishedHeadingLabel=All set
en.FinishedLabelNoIcons=Finanza is installed.
en.FinishedLabel=Finanza is installed.
en.ClickFinish=
en.ClickNext=
en.ButtonNext=&Next
en.ButtonInstall=&Install
en.ButtonFinish=&Finish
en.ButtonCancel=Cancel
en.ButtonBack=< &Back

[CustomMessages]
fr.Desktop=Icône sur le Bureau
en.Desktop=Desktop icon
fr.Startup=Lancer Finanza au démarrage de Windows
en.Startup=Start Finanza with Windows
fr.Open=Ouvrir Finanza
en.Open=Open Finanza

[Tasks]
Name: "desktopicon"; Description: "{cm:Desktop}"
Name: "startup"; Description: "{cm:Startup}"; Flags: unchecked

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
Filename: "{app}\Finanza.exe"; Parameters: "-m finanza.lanceur"; WorkingDir: "{app}"; Description: "{cm:Open}"; Flags: nowait postinstall skipifsilent
; après une mise à jour lancée depuis l'app (installation silencieuse), Finanza redémarre tout seul
Filename: "{app}\Finanza.exe"; Parameters: "-m finanza.lanceur"; WorkingDir: "{app}"; Flags: nowait; Check: WizardSilent

[UninstallRun]
; ne ferme que le Finanza de ce dossier (un autre programme du même nom n'est pas touché)
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -Command ""Get-Process Finanza -ErrorAction SilentlyContinue | Where-Object {{ $_.Path -like '{app}\*' } | Stop-Process -Force"""; Flags: runhidden; RunOnceId: "StopFinanza"

[UninstallDelete]
Type: files; Name: "{app}\langue.txt"
Type: filesandordirs; Name: "{app}\__pycache__"
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\Lib"

[Code]
// La langue choisie à l'installation est celle de l'app au premier lancement
procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
    SaveStringToFile(ExpandConstant('{app}\langue.txt'), ActiveLanguage, False);
end;

// La page Options est la dernière avant l'installation : son bouton dit « Installer »
procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = wpSelectTasks then
    WizardForm.NextButton.Caption := SetupMessage(msgButtonInstall);
end;
