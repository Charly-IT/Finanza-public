# Essaie un installateur comme le ferait un utilisateur : installation, démarrage, désinstallation. S'arrête en erreur au premier défaut.
# Usage : pwsh -File outils\essai_installateur.ps1 -Setup dist\Finanza-Setup-0.3.0.exe
# GitHub le lance avant chaque publication : un installateur qui ne marche pas n'est jamais proposé.
param([Parameter(Mandatory = $true)][string]$Setup)
$ErrorActionPreference = "Stop"
if ($Setup -notmatch 'Finanza-Setup-(\d+\.\d+\.\d+)\.exe$') { throw "Installateur attendu : Finanza-Setup-X.Y.Z.exe" }
$version = $Matches[1]
$cle = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{3D36CE12-19CA-49DB-A10A-BB905A5A6891}_is1"
if (Test-Path $cle) { throw "Finanza est installé sur ce PC : l'essai prendrait sa place." }

$essai = Join-Path ([IO.Path]::GetTempPath()) "finanza-essai-$PID"
$dossier = Join-Path $essai "Finanza"
$env:FINANZA_DATA = Join-Path $essai "donnees"
$env:FINANZA_PORT = "8796"
$env:FINANZA_LOCK = "off"

function Attends([string]$quoi, [int]$secondes, [scriptblock]$fait) {
  $t = Get-Date
  while (-not (& $fait)) {
    if (((Get-Date) - $t).TotalSeconds -gt $secondes) { throw "$quoi : toujours rien après $secondes secondes." }
    Start-Sleep -Milliseconds 300
  }
  Write-Host ("{0} : {1:0.0} s" -f $quoi, ((Get-Date) - $t).TotalSeconds)
}
function Lance([string]$programme, [string]$options) {
  $p = Start-Process $programme $options -PassThru
  Attends (Split-Path -Leaf $programme) 180 { $p.HasExited }
  if ($p.ExitCode) { throw "$programme : code $($p.ExitCode)" }
}

Lance (Resolve-Path $Setup).Path "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /LANG=fr /TASKS= /DIR=`"$dossier`""
$vus = @(Get-ChildItem $dossier | ForEach-Object { $_.Name })          # sans les éléments masqués, comme dans l'Explorateur
if ($vus.Count -ne 2 -or $vus -notcontains "Finanza.exe" -or -not ($vus -like "*.lnk")) { throw "Dans le dossier, on doit voir Finanza et son désinstallateur, pas : $($vus -join ', ')" }

Start-Process (Join-Path $dossier "Finanza.exe") "-m finanza.lanceur --arriere-plan" -WorkingDirectory $dossier
Attends "Finanza $version répond" 120 {
  try { (Invoke-RestMethod "http://127.0.0.1:$env:FINANZA_PORT/api/health" -TimeoutSec 3).version -eq $version } catch { $false }
}

Lance (Join-Path $dossier "moteur\unins000.exe") "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART"
Attends "Dossier supprimé" 60 { -not (Test-Path $dossier) }
if (Test-Path $cle) { throw "Finanza est encore dans la liste des applications de Windows." }
if (-not (Test-Path (Join-Path $env:FINANZA_DATA "finanza.db"))) { throw "La désinstallation a effacé les données." }
Remove-Item -Recurse -Force $essai -ErrorAction SilentlyContinue
Write-Host "Installateur $version : tout va bien."
