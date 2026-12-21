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
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
Name: "it"; MessagesFile: "compiler:Languages\Italian.isl"
Name: "pt"; MessagesFile: "compiler:Languages\Portuguese.isl"
Name: "nl"; MessagesFile: "compiler:Languages\Dutch.isl"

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
es.SetupWindowTitle=Instalar Finanza
es.WelcomeLabel1=Bienvenido
es.WelcomeLabel2=Finanza {#AppVersion} se instalará en este PC.%n%nTus datos se quedan en tu ordenador. No se envía nada a ningún sitio.
es.WizardSelectDir=Ubicación
es.SelectDirLabel3=Finanza se instalará en esta carpeta.
es.SelectDirBrowseLabel=Para elegir otra carpeta, haz clic en Examinar.
es.DiskSpaceMBLabel=Espacio necesario: [mb] MB.
es.WizardSelectTasks=Opciones
es.WizardInstalling=Instalando
es.FinishedHeadingLabel=Todo listo
es.FinishedLabelNoIcons=Finanza está instalado.
es.FinishedLabel=Finanza está instalado.
es.ButtonNext=&Siguiente
es.ButtonInstall=&Instalar
es.ButtonFinish=&Terminar
es.ButtonCancel=Cancelar
es.ButtonBack=< &Atrás
es.SelectDirDesc=
es.SelectTasksDesc=
es.SelectTasksLabel2=
es.InstallingLabel=
es.ClickFinish=
es.ClickNext=
de.SetupWindowTitle=Finanza installieren
de.WelcomeLabel1=Willkommen
de.WelcomeLabel2=Finanza {#AppVersion} wird auf diesem PC installiert.%n%nDeine Daten bleiben auf deinem Computer. Nichts wird irgendwohin gesendet.
de.WizardSelectDir=Speicherort
de.SelectDirLabel3=Finanza wird in diesem Ordner installiert.
de.SelectDirBrowseLabel=Klicke auf Durchsuchen, um einen anderen Ordner zu wählen.
de.DiskSpaceMBLabel=Benötigter Platz: [mb] MB.
de.WizardSelectTasks=Optionen
de.WizardInstalling=Installation
de.FinishedHeadingLabel=Fertig
de.FinishedLabelNoIcons=Finanza ist installiert.
de.FinishedLabel=Finanza ist installiert.
de.ButtonNext=&Weiter
de.ButtonInstall=&Installieren
de.ButtonFinish=&Fertigstellen
de.ButtonCancel=Abbrechen
de.ButtonBack=< &Zurück
de.SelectDirDesc=
de.SelectTasksDesc=
de.SelectTasksLabel2=
de.InstallingLabel=
de.ClickFinish=
de.ClickNext=
it.SetupWindowTitle=Installa Finanza
it.WelcomeLabel1=Benvenuto
it.WelcomeLabel2=Finanza {#AppVersion} verrà installato su questo PC.%n%nI tuoi dati restano sul tuo computer. Niente viene inviato altrove.
it.WizardSelectDir=Posizione
it.SelectDirLabel3=Finanza verrà installato in questa cartella.
it.SelectDirBrowseLabel=Per scegliere un'altra cartella, fai clic su Sfoglia.
it.DiskSpaceMBLabel=Spazio richiesto: [mb] MB.
it.WizardSelectTasks=Opzioni
it.WizardInstalling=Installazione
it.FinishedHeadingLabel=Tutto pronto
it.FinishedLabelNoIcons=Finanza è installato.
it.FinishedLabel=Finanza è installato.
it.ButtonNext=&Avanti
it.ButtonInstall=&Installa
it.ButtonFinish=&Fine
it.ButtonCancel=Annulla
it.ButtonBack=< &Indietro
it.SelectDirDesc=
it.SelectTasksDesc=
it.SelectTasksLabel2=
it.InstallingLabel=
it.ClickFinish=
it.ClickNext=
pt.SetupWindowTitle=Instalar o Finanza
pt.WelcomeLabel1=Bem-vindo
pt.WelcomeLabel2=O Finanza {#AppVersion} vai ser instalado neste PC.%n%nOs teus dados ficam no teu computador. Nada é enviado para lado nenhum.
pt.WizardSelectDir=Localização
pt.SelectDirLabel3=O Finanza será instalado nesta pasta.
pt.SelectDirBrowseLabel=Para escolher outra pasta, clica em Procurar.
pt.DiskSpaceMBLabel=Espaço necessário: [mb] MB.
pt.WizardSelectTasks=Opções
pt.WizardInstalling=A instalar
pt.FinishedHeadingLabel=Está pronto
pt.FinishedLabelNoIcons=O Finanza está instalado.
pt.FinishedLabel=O Finanza está instalado.
pt.ButtonNext=&Seguinte
pt.ButtonInstall=&Instalar
pt.ButtonFinish=&Concluir
pt.ButtonCancel=Cancelar
pt.ButtonBack=< &Anterior
pt.SelectDirDesc=
pt.SelectTasksDesc=
pt.SelectTasksLabel2=
pt.InstallingLabel=
pt.ClickFinish=
pt.ClickNext=
nl.SetupWindowTitle=Finanza installeren
nl.WelcomeLabel1=Welkom
nl.WelcomeLabel2=Finanza {#AppVersion} wordt op deze pc geïnstalleerd.%n%nJe gegevens blijven op je computer. Er wordt niets verstuurd.
nl.WizardSelectDir=Locatie
nl.SelectDirLabel3=Finanza wordt in deze map geïnstalleerd.
nl.SelectDirBrowseLabel=Klik op Bladeren om een andere map te kiezen.
nl.DiskSpaceMBLabel=Benodigde ruimte: [mb] MB.
nl.WizardSelectTasks=Opties
nl.WizardInstalling=Installeren
nl.FinishedHeadingLabel=Klaar
nl.FinishedLabelNoIcons=Finanza is geïnstalleerd.
nl.FinishedLabel=Finanza is geïnstalleerd.
nl.ButtonNext=&Volgende
nl.ButtonInstall=&Installeren
nl.ButtonFinish=&Voltooien
nl.ButtonCancel=Annuleren
nl.ButtonBack=< &Vorige
nl.SelectDirDesc=
nl.SelectTasksDesc=
nl.SelectTasksLabel2=
nl.InstallingLabel=
nl.ClickFinish=
nl.ClickNext=

[CustomMessages]
fr.Desktop=Icône sur le Bureau
en.Desktop=Desktop icon
fr.Startup=Lancer Finanza au démarrage de Windows
en.Startup=Start Finanza with Windows
fr.Open=Ouvrir Finanza
en.Open=Open Finanza
es.Desktop=Icono en el escritorio
es.Startup=Iniciar Finanza con Windows
es.Open=Abrir Finanza
de.Desktop=Symbol auf dem Desktop
de.Startup=Finanza mit Windows starten
de.Open=Finanza öffnen
it.Desktop=Icona sul desktop
it.Startup=Avvia Finanza con Windows
it.Open=Apri Finanza
pt.Desktop=Ícone no ambiente de trabalho
pt.Startup=Iniciar o Finanza com o Windows
pt.Open=Abrir o Finanza
nl.Desktop=Pictogram op het bureaublad
nl.Startup=Finanza starten met Windows
nl.Open=Finanza openen
fr.Ia=Installer aussi l'IA locale (gratuite, environ 4 Go, en arrière-plan)
en.Ia=Also install the local AI (free, about 4 GB, in the background)
es.Ia=Instalar también la IA local (gratis, unos 4 GB, en segundo plano)
de.Ia=Auch die lokale KI installieren (kostenlos, etwa 4 GB, im Hintergrund)
it.Ia=Installa anche l'IA locale (gratuita, circa 4 GB, in background)
pt.Ia=Instalar também a IA local (gratuita, cerca de 4 GB, em segundo plano)
nl.Ia=Ook de lokale AI installeren (gratis, ongeveer 4 GB, op de achtergrond)

[Tasks]
Name: "desktopicon"; Description: "{cm:Desktop}"
Name: "startup"; Description: "{cm:Startup}"
Name: "ia"; Description: "{cm:Ia}"; Flags: unchecked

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
Type: files; Name: "{app}\ia.txt"
Type: filesandordirs; Name: "{app}\__pycache__"
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\Lib"

[Code]
// La langue choisie à l'installation est celle de l'app au premier lancement
procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    SaveStringToFile(ExpandConstant('{app}\langue.txt'), ActiveLanguage, False);
    // Case « IA locale » : Finanza l'installe lui-même au premier lancement (jamais lors d'une mise à jour silencieuse)
    if (not WizardSilent) and WizardIsTaskSelected('ia') then
      SaveStringToFile(ExpandConstant('{app}\ia.txt'), '1', False);
  end;
end;

// La page Options est la dernière avant l'installation : son bouton dit « Installer »
procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = wpSelectTasks then
    WizardForm.NextButton.Caption := SetupMessage(msgButtonInstall);
end;
