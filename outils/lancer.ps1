# Lance Finanza sur ce PC (Windows). Usage : powershell -ExecutionPolicy Bypass -File outils\lancer.ps1 [-Port 8790]
# Crée l'environnement Python au premier lancement. Données : dossier FINANZA_DATA, sinon %USERPROFILE%\.finanza
param([int]$Port = 8780)
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    Write-Host "Première installation de l'environnement Python..."
    py -3 -m venv (Join-Path $root ".venv")
    & $py -m pip install -q -r (Join-Path $root "requirements.txt")
}
$busy = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($busy) { Write-Host "Le port $Port est déjà utilisé : Finanza tourne peut-être déjà. Ouvre http://127.0.0.1:$Port"; exit 1 }
$env:FINANZA_PORT = "$Port"
Write-Host "Finanza démarre sur http://127.0.0.1:$Port (Ctrl+C pour arrêter)"
Set-Location (Join-Path $root "src")
& $py -m finanza
