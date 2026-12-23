# Fabrique l'installateur Windows : dist\Finanza-Setup-<version>.exe
# Usage : powershell -ExecutionPolicy Bypass -File installateur\fabriquer.ps1   (version lue dans src\finanza\__init__.py)
# Il faut Inno Setup 6 (gratuit) et un Python 3 quelconque pour pip. Tout le reste est téléchargé depuis python.org et PyPI.
# -Bibliotheques : prend les dernières versions des bibliothèques et les fixe dans requirements-app.txt.
param([string]$Version = "", [string]$Iscc = "", [switch]$Bibliotheques)
$ErrorActionPreference = "Stop"
$code = (Select-String -Path (Join-Path (Split-Path -Parent $PSScriptRoot) "src\finanza\__init__.py") -Pattern '__version__ = "(.+)"').Matches[0].Groups[1].Value
if (-not $Version) { $Version = $code }
if ($Version -ne $code) { throw "Version demandée $Version, mais le code est en $code." }
$PyVer = "3.12.10"                      # Python embarqué (version officielle « embeddable » de python.org)
$root = Split-Path -Parent $PSScriptRoot
$build = Join-Path $root "build"
$py = Join-Path $build "moteur"            # tout ce qui fait tourner Finanza, rangé dans un seul dossier
if (Test-Path $build) { Remove-Item -Recurse -Force $build }
New-Item -ItemType Directory -Force $py, (Join-Path $build "app") | Out-Null

# 1. Python embarqué
$zip = Join-Path $build "python-embed.zip"
Invoke-WebRequest "https://www.python.org/ftp/python/$PyVer/python-$PyVer-embed-amd64.zip" -OutFile $zip -UseBasicParsing
Expand-Archive $zip -DestinationPath $py
Remove-Item $zip
$tag = ($PyVer.Split(".")[0..1] -join "")
$pth = "python$tag.zip`r`n.`r`napp`r`nLib\site-packages`r`n"
Set-Content -Path (Join-Path $py "python$tag._pth") -Encoding ascii -Value ($pth + "import site`r`n")   # lit sitecustomize.py
Copy-Item (Join-Path $PSScriptRoot "sitecustomize.py") $py

# 2. Bibliothèques (roues Windows 64 bits pour ce Python, sans rien compiler)
$site = Join-Path $py "Lib\site-packages"
# proxy_tools (utilisé par la fenêtre pywebview) n'existe qu'en sources : on en fait une roue Python pure d'abord
$roues = Join-Path $build "roues"
python -m pip wheel --quiet --disable-pip-version-check --no-deps -w $roues proxy_tools==0.1.0
if ($LASTEXITCODE -ne 0) { throw "pip wheel a échoué." }
$liste = Join-Path $PSScriptRoot "requirements-app.txt"
$voulu = if ($Bibliotheques) { "fastapi", "uvicorn", "truststore", "pywebview", "cryptography", "pypdf" } else { "-r", $liste }
python -m pip install --find-links $roues --quiet --disable-pip-version-check --target $site --platform win_amd64 --python-version $PyVer `
  --implementation cp --only-binary=:all: @voulu
if ($LASTEXITCODE -ne 0) { throw "pip install a échoué." }
Remove-Item -Recurse -Force $roues
$noms = [string[]](Get-ChildItem $site -Directory -Filter "*.dist-info" | ForEach-Object { $_.Name -replace '\.dist-info$' })
[Array]::Sort($noms, [StringComparer]::Ordinal)
if ($Bibliotheques) {
  $texte = @(Get-Content $liste -Encoding UTF8 | Where-Object { $_ -like "#*" }) + ($noms -replace '-([^-]+)$', '==$1')
  [IO.File]::WriteAllText($liste, ($texte -join "`r`n") + "`r`n")
}
if (@(Get-Content $liste | Where-Object { $_ -match "==" }).Count -ne $noms.Count) { throw "requirements-app.txt ne fixe pas toutes les bibliothèques : relance avec -Bibliotheques." }

# 3. Le code de Finanza
Copy-Item -Recurse (Join-Path $root "src\finanza") (Join-Path $build "app\finanza")
Get-ChildItem (Join-Path $build "app"), $site -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force
# déjà compilé : premier lancement et relais entre deux versions bien plus rapides (vérifié par empreinte, sans dépendre des dates des fichiers)
& (Join-Path $py "python.exe") -m compileall -q -f --invalidation-mode checked-hash (Join-Path $build "app") $site (Join-Path $py "sitecustomize.py")
if ($LASTEXITCODE -ne 0) { throw "Compilation du code." }

# 4. Finanza.exe : le programme de Python, avec le nom et l'icône de Finanza, qui cherche ses bibliothèques dans moteur\
& (Join-Path $py "python.exe") (Join-Path $PSScriptRoot "programme.py") $py (Join-Path $PSScriptRoot "finanza.ico") (Join-Path $build "Finanza.exe")
if ($LASTEXITCODE -ne 0) { throw "Fabrication de Finanza.exe." }
"python.exe", "pythonw.exe", "python.cat" | ForEach-Object { Remove-Item (Join-Path $py $_) }

# 5. Empreinte de Python, des bibliothèques et de Finanza.exe. Tant qu'elle ne change pas, une mise à jour ne remplace que le code,
#    pendant que Finanza tourne. C'est pour ça que requirements-app.txt fixe toutes les versions.
function Empreinte([string]$nom, [string[]]$quoi) {
  $hex = [BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash([Text.Encoding]::UTF8.GetBytes($quoi -join "|")))
  $v = $hex.Replace("-", "").Substring(0, 16).ToLower()
  Set-Content -Path (Join-Path $build $nom) -Encoding ascii -NoNewline -Value $v
  return $v
}
$ico = (Get-FileHash (Join-Path $PSScriptRoot "finanza.ico") -Algorithm SHA256).Hash
$faits = "programme.py", "sitecustomize.py" | ForEach-Object { [IO.File]::ReadAllText((Join-Path $PSScriptRoot $_)).Replace("`r", "") }
$runtime = Empreinte "runtime.txt" (@($PyVer, $pth) + $noms + $ico + $faits)
# Celle de la 1.15.0, où tout était à plat : elle peut encore recevoir le code seul tant que Python et les bibliothèques sont les mêmes
Empreinte "runtime-a-plat.txt" (@($PyVer, $pth) + $noms + "009B1EE69807AF59F3B0BC40703C489FFA1861A25DA2A3372E4905786F8C0E87") | Out-Null

# 6. L'installateur
if (-not $Iscc) {
  $Iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe", "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") |
    Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $Iscc) { throw "Inno Setup 6 introuvable (https://jrsoftware.org/isdl.php)." }
& $Iscc "/DAppVersion=$Version" (Join-Path $root "installateur\finanza.iss")
if ($LASTEXITCODE -ne 0) { throw "Inno Setup a échoué." }
$out = Join-Path $root "dist\Finanza-Setup-$Version.exe"
Write-Host "Installateur prêt : $out, moteur $runtime ($([math]::Round((Get-Item $out).Length / 1MB, 1)) Mo)"
