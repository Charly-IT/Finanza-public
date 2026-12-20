# Fabrique l'installateur Windows : dist\Finanza-Setup-<version>.exe
# Usage : powershell -ExecutionPolicy Bypass -File installateur\fabriquer.ps1   (version lue dans src\finanza\__init__.py)
# Il faut Inno Setup 6 (gratuit) et un Python 3 quelconque pour pip. Tout le reste est téléchargé depuis python.org et PyPI.
param([string]$Version = "", [string]$Iscc = "")
$ErrorActionPreference = "Stop"
$code = (Select-String -Path (Join-Path (Split-Path -Parent $PSScriptRoot) "src\finanza\__init__.py") -Pattern '__version__ = "(.+)"').Matches[0].Groups[1].Value
if (-not $Version) { $Version = $code }
if ($Version -ne $code) { throw "Version demandée $Version, mais le code est en $code." }
$PyVer = "3.12.10"                      # Python embarqué (version officielle « embeddable » de python.org)
$root = Split-Path -Parent $PSScriptRoot
$build = Join-Path $root "build"
$py = Join-Path $build "python"
if (Test-Path $build) { Remove-Item -Recurse -Force $build }
New-Item -ItemType Directory -Force $py, (Join-Path $build "app") | Out-Null

# 1. Python embarqué
$zip = Join-Path $build "python-embed.zip"
Invoke-WebRequest "https://www.python.org/ftp/python/$PyVer/python-$PyVer-embed-amd64.zip" -OutFile $zip -UseBasicParsing
Expand-Archive $zip -DestinationPath $py
Remove-Item $zip
$tag = ($PyVer.Split(".")[0..1] -join "")
Set-Content -Path (Join-Path $py "python$tag._pth") -Encoding ascii -Value "python$tag.zip`r`n.`r`napp`r`nLib\site-packages`r`n"

# 2. Bibliothèques (roues Windows 64 bits pour ce Python, sans rien compiler)
$site = Join-Path $py "Lib\site-packages"
# proxy_tools (utilisé par la fenêtre pywebview) n'existe qu'en sources : on en fait une roue Python pure d'abord
$roues = Join-Path $build "roues"
python -m pip wheel --quiet --disable-pip-version-check --no-deps -w $roues proxy_tools
if ($LASTEXITCODE -ne 0) { throw "pip wheel a échoué." }
python -m pip install --find-links $roues --quiet --disable-pip-version-check --target $site --platform win_amd64 --python-version $PyVer `
  --implementation cp --only-binary=:all: -r (Join-Path $root "installateur\requirements-app.txt")
if ($LASTEXITCODE -ne 0) { throw "pip install a échoué." }
Remove-Item -Recurse -Force $roues

# 3. Le code de Finanza
Copy-Item -Recurse (Join-Path $root "src\finanza") (Join-Path $build "app\finanza")
Get-ChildItem (Join-Path $build "app") -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force

# 4. L'installateur
if (-not $Iscc) {
  $Iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe", "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") |
    Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $Iscc) { throw "Inno Setup 6 introuvable (https://jrsoftware.org/isdl.php)." }
& $Iscc "/DAppVersion=$Version" (Join-Path $root "installateur\finanza.iss")
if ($LASTEXITCODE -ne 0) { throw "Inno Setup a échoué." }
$out = Join-Path $root "dist\Finanza-Setup-$Version.exe"
Write-Host "Installateur prêt : $out ($([math]::Round((Get-Item $out).Length / 1MB, 1)) Mo)"
