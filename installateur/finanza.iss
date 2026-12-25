; Installateur Windows de Finanza (Inno Setup 6, gratuit). Fabriqué par GitHub Actions : voir .github/workflows/release.yml
; Contenu attendu dans build\ : Finanza.exe, moteur\ (Python embarqué, son ._pth et Lib\site-packages), app\finanza\ (le code) et runtime.txt.
;
; Dans le dossier d'installation, on ne voit que Finanza et son désinstallateur. Tout le reste est dans moteur\, un dossier masqué.
; Jusqu'à la 1.15.0, tout était à plat à côté de Finanza.exe : la première installation complète range le dossier (procédure Range).
;
; Trois façons de s'en servir :
; - à la main : l'assistant habituel ;
; - /MAJ=chaud (lancé par Finanza, updater.py) : ne remplace que le code, pendant que Finanza tourne. Refusé (code de sortie 7) si
;   runtime.txt, l'empreinte de Python et des bibliothèques, n'est pas celle déjà installée ;
; - /RELANCE=fond, fenetre ou non (lancé par Finanza) : installation complète sans rien montrer, puis Finanza repart comme il était,
;   même si l'installation a échoué.
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define Id "{3D36CE12-19CA-49DB-A10A-BB905A5A6891}"
#define Runtime Trim(FileRead(FileOpen("..\build\runtime.txt")))
#define RuntimeAPlat Trim(FileRead(FileOpen("..\build\runtime-a-plat.txt")))
#define User32 "user32.dll"
#define Kernel32 "kernel32.dll"

[Setup]
AppId={{#Id}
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
; Fiche du fichier (Propriétés > Détails) : sans version ni auteur, un installateur paraît plus suspect aux antivirus
VersionInfoVersion={#AppVersion}
VersionInfoCopyright=© 2026 Les contributeurs de Finanza (licence MIT)
VersionInfoOriginalFileName=Finanza-Setup-{#AppVersion}.exe
SetupIconFile=finanza.ico
UninstallFilesDir={code:Moteur}
UninstallDisplayIcon={code:Moteur}\finanza.ico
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
; Journal « Setup Log … » dans le dossier temporaire de Windows : dit pourquoi une installation a échoué
SetupLogging=yes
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
fr.WelcomeLabel2=Finanza {#AppVersion} va s'installer sur ce PC.%n%nTes données restent sur ton ordinateur. Elles ne vont en ligne, chiffrées, que si tu le demandes.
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
en.WelcomeLabel2=Finanza {#AppVersion} will be installed on this PC.%n%nYour data stays on your computer. It only goes online, encrypted, if you ask for it.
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
es.WelcomeLabel2=Finanza {#AppVersion} se instalará en este PC.%n%nTus datos se quedan en tu ordenador. Solo van a Internet, cifrados, si tú lo pides.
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
de.WelcomeLabel2=Finanza {#AppVersion} wird auf diesem PC installiert.%n%nDeine Daten bleiben auf deinem Computer. Online gehen sie nur verschlüsselt und nur, wenn du es willst.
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
it.WelcomeLabel2=Finanza {#AppVersion} verrà installato su questo PC.%n%nI tuoi dati restano sul tuo computer. Vanno online, cifrati, solo se lo chiedi tu.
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
pt.WelcomeLabel2=O Finanza {#AppVersion} vai ser instalado neste PC.%n%nOs teus dados ficam no teu computador. Só vão para a Internet, cifrados, se o pedires.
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
nl.WelcomeLabel2=Finanza {#AppVersion} wordt op deze pc geïnstalleerd.%n%nJe gegevens blijven op je computer. Ze gaan alleen versleuteld online, en alleen als je daar zelf om vraagt.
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
; Le désinstallateur
fr.UninstallAppFullTitle=Désinstaller %1
fr.ConfirmUninstall=Désinstaller %1 ?%n%nTes données restent sur ce PC, dans le dossier .finanza. Tu les retrouveras si tu réinstalles %1.
fr.UninstallStatusLabel=
fr.UninstalledAll=%1 est désinstallé.
fr.UninstalledMost=%1 est désinstallé.%n%nCertains fichiers n'ont pas pu être supprimés : tu peux les effacer à la main.
fr.WizardUninstalling=Désinstallation
en.UninstallAppFullTitle=Uninstall %1
en.ConfirmUninstall=Uninstall %1?%n%nYour data stays on this PC, in the .finanza folder. You will find it again if you reinstall %1.
en.UninstallStatusLabel=
en.UninstalledAll=%1 is uninstalled.
en.UninstalledMost=%1 is uninstalled.%n%nSome files could not be removed: you can delete them by hand.
en.WizardUninstalling=Uninstalling
es.UninstallAppFullTitle=Desinstalar %1
es.ConfirmUninstall=¿Desinstalar %1?%n%nTus datos se quedan en este PC, en la carpeta .finanza. Los recuperarás si vuelves a instalar %1.
es.UninstallStatusLabel=
es.UninstalledAll=%1 está desinstalado.
es.UninstalledMost=%1 está desinstalado.%n%nAlgunos archivos no se han podido eliminar: puedes borrarlos a mano.
es.WizardUninstalling=Desinstalación
de.UninstallAppFullTitle=%1 deinstallieren
de.ConfirmUninstall=%1 deinstallieren?%n%nDeine Daten bleiben auf diesem PC, im Ordner .finanza. Du findest sie wieder, wenn du %1 neu installierst.
de.UninstallStatusLabel=
de.UninstalledAll=%1 ist deinstalliert.
de.UninstalledMost=%1 ist deinstalliert.%n%nEinige Dateien konnten nicht entfernt werden: Du kannst sie von Hand löschen.
de.WizardUninstalling=Deinstallation
it.UninstallAppFullTitle=Disinstalla %1
it.ConfirmUninstall=Disinstallare %1?%n%nI tuoi dati restano su questo PC, nella cartella .finanza. Li ritroverai se reinstalli %1.
it.UninstallStatusLabel=
it.UninstalledAll=%1 è disinstallato.
it.UninstalledMost=%1 è disinstallato.%n%nAlcuni file non sono stati rimossi: puoi eliminarli a mano.
it.WizardUninstalling=Disinstallazione
pt.UninstallAppFullTitle=Desinstalar o %1
pt.ConfirmUninstall=Desinstalar o %1?%n%nOs teus dados ficam neste PC, na pasta .finanza. Voltas a encontrá-los se reinstalares o %1.
pt.UninstallStatusLabel=
pt.UninstalledAll=O %1 está desinstalado.
pt.UninstalledMost=O %1 está desinstalado.%n%nAlguns ficheiros não puderam ser removidos: podes apagá-los à mão.
pt.WizardUninstalling=Desinstalação
nl.UninstallAppFullTitle=%1 verwijderen
nl.ConfirmUninstall=%1 verwijderen?%n%nJe gegevens blijven op deze pc, in de map .finanza. Je vindt ze terug als je %1 opnieuw installeert.
nl.UninstallStatusLabel=
nl.UninstalledAll=%1 is verwijderd.
nl.UninstalledMost=%1 is verwijderd.%n%nSommige bestanden konden niet worden verwijderd: je kunt ze zelf wissen.
nl.WizardUninstalling=Verwijderen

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
; le code et les bibliothèques sont remplacés en entier (les données, elles, sont ailleurs et ne sont jamais touchées)
Type: filesandordirs; Name: "{code:Moteur}\app-neuf"
Type: filesandordirs; Name: "{app}\moteur\app"; Check: not Chaud
Type: filesandordirs; Name: "{app}\moteur\app-avant"; Check: not Chaud
Type: filesandordirs; Name: "{app}\moteur\app-ko"; Check: not Chaud
Type: filesandordirs; Name: "{app}\moteur\Lib"; Check: not Chaud
; restes d'une installation coupée en route (PC éteint)
Type: files; Name: "{app}\is-*.tmp"; Check: not Chaud
Type: files; Name: "{app}\moteur\is-*.tmp"; Check: not Chaud

[Dirs]
Name: "{app}\moteur"; Attribs: hidden; Check: not Chaud

[Files]
Source: "..\build\moteur\*"; DestDir: "{app}\moteur"; Flags: ignoreversion recursesubdirs createallsubdirs; Check: not Chaud
Source: "..\build\app\*"; DestDir: "{code:DossierDuCode}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "*.ico"; DestDir: "{app}\moteur"; Flags: ignoreversion; Check: not Chaud
Source: "..\build\runtime.txt"; DestDir: "{app}\moteur"; Flags: ignoreversion; Check: not Chaud
; en dernier : si l'installation s'arrête avant, l'ancien Finanza marche encore
Source: "..\build\Finanza.exe"; DestDir: "{app}"; Flags: ignoreversion; Check: not Chaud

[Icons]
Name: "{app}\{cm:UninstallProgram,Finanza}"; Filename: "{uninstallexe}"; IconFilename: "{app}\moteur\desinstaller.ico"; Check: not Chaud
Name: "{autoprograms}\Finanza"; Filename: "{app}\Finanza.exe"; Parameters: "-m finanza.lanceur"; WorkingDir: "{app}"; AppUserModelID: "Finanza.Finanza"; Check: Icone('{autoprograms}')
Name: "{autodesktop}\Finanza"; Filename: "{app}\Finanza.exe"; Parameters: "-m finanza.lanceur"; WorkingDir: "{app}"; AppUserModelID: "Finanza.Finanza"; Tasks: desktopicon; Check: Icone('{autodesktop}')
Name: "{userstartup}\Finanza"; Filename: "{app}\Finanza.exe"; Parameters: "-m finanza.lanceur --arriere-plan"; WorkingDir: "{app}"; Tasks: startup; Check: Icone('{userstartup}')

[Run]
Filename: "{app}\Finanza.exe"; Parameters: "-m finanza.lanceur"; WorkingDir: "{app}"; Description: "{cm:Open}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
; ne ferme que le Finanza de ce dossier (un autre programme du même nom n'est pas touché)
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -Command ""Get-Process Finanza -ErrorAction SilentlyContinue | Where-Object {{ $_.Path -like '{app}\*' } | Stop-Process -Force"""; Flags: runhidden; RunOnceId: "StopFinanza"

[UninstallDelete]
; tout y est à Finanza : le code des mises à jour à chaud, langue.txt, ce qu'une installation coupée en route a laissé…
; (désinstallé avant d'avoir été rangé, il suffit du journal de l'ancienne installation)
Type: filesandordirs; Name: "{app}\moteur"
Type: files; Name: "{app}\finanza.ico"
; le journal d'une installation à plat, où la création du dossier était notée, est parti avec elle
Type: dirifempty; Name: "{app}"; Check: APlat

[Code]
var
  Dossier: String;   // là où Finanza est installé
  Suite: String;     // installation lancée par Finanza : ce qui repart ensuite (fenetre, reduite, fond, non). Vide : lancée à la main

function FindWindowEx(Parent, Apres: HWND; Classe: Cardinal; Titre: String): HWND;
  external 'FindWindowExW@{#User32} stdcall';
function GetClassName(Fenetre: HWND; Nom: String; Max: Integer): Integer;
  external 'GetClassNameW@{#User32} stdcall';
function GetForegroundWindow: HWND;
  external 'GetForegroundWindow@{#User32} stdcall';
function GetWindowLong(Fenetre: HWND; Quoi: Integer): Longint;
  external 'GetWindowLongW@{#User32} stdcall';
function SetWindowLong(Fenetre: HWND; Quoi: Integer; Valeur: Longint): Longint;
  external 'SetWindowLongW@{#User32} stdcall';
function SetLayeredWindowAttributes(Fenetre: HWND; Couleur: Cardinal; Alpha: Byte; Quoi: Cardinal): Boolean;
  external 'SetLayeredWindowAttributes@{#User32} stdcall';
function SetFileAttributes(Nom: String; Attributs: Cardinal): Boolean;
  external 'SetFileAttributesW@{#Kernel32} stdcall';

// Mise à jour à chaud : seul le code change, Finanza continue de tourner
function Chaud: Boolean;
begin
  Result := ExpandConstant('{param:MAJ|}') = 'chaud';
end;

// Installé par la 1.15.0 ou avant : Python est à plat à côté de Finanza.exe (finanza.ico : c'est bien le nôtre)
function APlat: Boolean;
begin
  Result := FileExists(ExpandConstant('{app}\python312._pth')) and FileExists(ExpandConstant('{app}\finanza.ico'));
end;

// Le dossier de tout ce qui fait tourner Finanza. À chaud, une installation à plat reste comme elle est : Finanza la fera ranger plus tard,
// quand personne ne s'en servira (updater.py)
function Moteur(Param: String): String;
begin
  Result := ExpandConstant('{app}');
  if not (Chaud and APlat) then Result := Result + '\moteur';
end;

function DossierDuCode(Param: String): String;
begin
  Result := Moteur('') + '\app';
  if Chaud then Result := Result + '-neuf';
end;

// Une mise à jour lancée par Finanza ne remet pas une icône que l'utilisateur a supprimée
function Icone(Ou: String): Boolean;
begin
  Result := not Chaud and ((Suite = '') or FileExists(ExpandConstant(Ou) + '\Finanza.lnk'));
end;

// La fenêtre de Finanza (Windows Forms), et pas un dossier ouvert ou un autre programme du même nom
function LaFenetre: HWND;
var
  Classe: String;
begin
  Result := FindWindowEx(0, 0, 0, 'Finanza');
  while Result <> 0 do
  begin
    SetLength(Classe, 100);
    GetClassName(Result, Classe, 100);
    if Pos('WindowsForms10.', Classe) = 1 then Exit;
    Result := FindWindowEx(0, Result, 0, 'Finanza');
  end;
end;

// Jusqu'à la 1.14, Finanza appelle l'installateur ainsi : /SILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS, puis s'arrête.
// (Un installateur ne peut pas se relancer lui-même : Inno Setup verrouille son propre fichier.)
function InitializeSetup: Boolean;
var
  Args: String;
  I: Integer;
  Fenetre: HWND;
begin
  Result := True;
  Fenetre := LaFenetre;
  Suite := ExpandConstant('{param:RELANCE|}');
  for I := 1 to ParamCount do
    Args := Args + ' ' + Uppercase(ParamStr(I));
  if (Suite = '') and (Pos(' /SILENT', Args) > 0) and (Pos(' /CLOSEAPPLICATIONS', Args) > 0) then
    if Fenetre <> 0 then Suite := 'fenetre' else Suite := 'fond';
  // La fenêtre revient comme elle était : devant si elle était devant, sinon dans la barre des tâches
  if (Suite = 'fenetre') and (GetForegroundWindow <> Fenetre) then Suite := 'reduite';
  if Suite <> '' then Log('Lancé par Finanza, suite : ' + Suite);
end;

// Lancée par Finanza, l'installation ne montre rien : ni fenêtre de progression, ni bouton dans la barre des tâches
procedure InitializeWizard;
begin
  Dossier := WizardDirValue;
  if Suite <> '' then
  begin
    SetWindowLong(WizardForm.Handle, -20, GetWindowLong(WizardForm.Handle, -20) or $08080080);   // transparente, sans bouton, ne prend pas la main
    SetLayeredWindowAttributes(WizardForm.Handle, 0, 0, 2);
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Ici: AnsiString;
  Voulu: String;
begin
  Dossier := ExpandConstant('{app}');
  if APlat then Voulu := '{#RuntimeAPlat}' else Voulu := '{#Runtime}';
  if Chaud and (not LoadStringFromFile(Moteur('') + '\runtime.txt', Ici) or (Trim(String(Ici)) <> Voulu)) then
    Result := 'runtime';
end;

// Un fichier peut être en train d'être lu (antivirus, page ouverte) : on insiste quelques secondes
function Renomme(De, A: String): Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to 60 do
  begin
    Result := RenameFile(De, A);
    if Result then Exit;
    Sleep(250);
  end;
end;

// L'ancien code reste à côté : Finanza y revient tout seul si le nouveau ne démarre pas
procedure Echange;
var
  Code: String;
begin
  Code := Moteur('') + '\app';
  DelTree(Code + '-avant', True, True, True);
  if Renomme(Code, Code + '-avant') then
    if not Renomme(Code + '-neuf', Code) then
      RenameFile(Code + '-avant', Code);
end;

// Supprime ces fichiers du dossier d'installation. Ceux qui sont encore lus (antivirus) ont quelques secondes pour se libérer.
// Vrai s'il n'en reste aucun
function Efface(Liste: String): Boolean;
var
  Noms: TStringList;
  I, Essai, Reste: Integer;
begin
  Noms := TStringList.Create;
  Noms.CommaText := Liste;
  for Essai := 1 to 20 do
  begin
    Reste := 0;
    for I := 0 to Noms.Count - 1 do
      if FileExists(Dossier + '\' + Noms[I]) and not DeleteFile(Dossier + '\' + Noms[I]) then
        Reste := Reste + 1;
    Result := Reste = 0;
    if Result then Break;
    Sleep(250);
  end;
  Noms.Free;
end;

// L'ancien désinstallateur, reconnu à son journal : un autre programme peut avoir laissé le sien dans ce dossier
procedure EffaceRetrait;
var
  I: Integer;
  Nom: String;
  Journal: AnsiString;
begin
  for I := 0 to 9 do
  begin
    Nom := 'unins00' + IntToStr(I);
    if LoadStringFromFile(Dossier + '\' + Nom + '.dat', Journal) and (Pos('{#Id}', String(Journal)) > 0) then
      Efface(Nom + '.exe,' + Nom + '.msg,' + Nom + '.dat');
  end;
end;

// Le moteur est dans son dossier : l'ancien, à plat, s'en va. Seuls ses fichiers sont supprimés, par leur nom.
// finanza.ico reste, masqué : une icône épinglée à la barre des tâches s'en sert encore.
// python312._pth, le signe d'une installation à plat, part en dernier et seulement s'il ne reste rien : arrêté en route (PC éteint)
// ou gêné par un fichier occupé, le rangement sera refait
procedure Range;
begin
  if not APlat then Exit;
  DelTree(Dossier + '\app', True, True, True);
  DelTree(Dossier + '\app-avant', True, True, True);
  DelTree(Dossier + '\app-neuf', True, True, True);
  DelTree(Dossier + '\app-ko', True, True, True);
  DelTree(Dossier + '\Lib', True, True, True);
  DelTree(Dossier + '\__pycache__', True, True, True);
  EffaceRetrait;
  SetFileAttributes(Dossier + '\finanza.ico', 2);
  if Efface('LICENSE.txt,python.cat,python.exe,pythonw.exe,python3.dll,python312.dll,python312.zip,libcrypto-3.dll,libffi-8.dll,libssl-3.dll,' +
    'sqlite3.dll,vcruntime140.dll,vcruntime140_1.dll,_asyncio.pyd,_bz2.pyd,_ctypes.pyd,_decimal.pyd,_elementtree.pyd,_hashlib.pyd,_lzma.pyd,' +
    '_msi.pyd,_multiprocessing.pyd,_overlapped.pyd,_queue.pyd,_socket.pyd,_sqlite3.pyd,_ssl.pyd,_uuid.pyd,_wmi.pyd,_zoneinfo.pyd,pyexpat.pyd,' +
    'select.pyd,unicodedata.pyd,winsound.pyd,langue.txt,ia.txt,runtime.txt') and not DirExists(Dossier + '\app') and
    not DirExists(Dossier + '\Lib') then
    Efface('python312._pth');
end;

// Réussie ou non, une installation complète lancée par Finanza le remet en marche
procedure DeinitializeSetup;
var
  Code: Integer;
begin
  if Dossier <> '' then
    if Suite = 'fenetre' then
      Exec(Dossier + '\Finanza.exe', '-m finanza.lanceur', Dossier, SW_SHOWNORMAL, ewNoWait, Code)
    else if Suite = 'reduite' then
      Exec(Dossier + '\Finanza.exe', '-m finanza.lanceur --reduite', Dossier, SW_SHOWNORMAL, ewNoWait, Code)
    else if Suite = 'fond' then
      Exec(Dossier + '\Finanza.exe', '-m finanza.lanceur --arriere-plan', Dossier, SW_SHOWNORMAL, ewNoWait, Code);
end;

// La langue choisie à l'installation est celle de l'app au premier lancement
procedure CurStepChanged(CurStep: TSetupStep);
begin
  // Le désinstallateur porte un nom dans la langue choisie : celui d'une autre langue ne reste pas à côté
  if (CurStep = ssInstall) and not Chaud then
    Efface('"Désinstaller Finanza.lnk","Uninstall Finanza.lnk","Desinstalar Finanza.lnk","Finanza entfernen.lnk","Disinstalla Finanza.lnk",' +
      '"Desinstalar o Finanza.lnk","Verwijder Finanza.lnk"');
  if CurStep = ssPostInstall then
  begin
    if Chaud then Echange else Range;
    SaveStringToFile(Moteur('') + '\langue.txt', ActiveLanguage, False);
    // Case « IA locale » : Finanza l'installe lui-même au premier lancement (jamais lors d'une mise à jour silencieuse)
    if (not WizardSilent) and WizardIsTaskSelected('ia') then
      SaveStringToFile(Moteur('') + '\ia.txt', '1', False);
  end;
end;

// La page Options est la dernière avant l'installation : son bouton dit « Installer »
procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = wpSelectTasks then
    WizardForm.NextButton.Caption := SetupMessage(msgButtonInstall);
end;
