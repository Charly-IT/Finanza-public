# Publie une version de Finanza, à jour partout.
# Usage : powershell -ExecutionPolicy Bypass -File outils\publier.ps1 -Version 0.3.0
# Avant : écris notes\<version>.md (ce qui change, en quelques lignes).
# Le script : met __version__ à jour, refait CHANGELOG.md, lance le garde-fou et les tests, enregistre,
# envoie sur GitHub puis envoie l'étiquette vX.Y.Z. GitHub fabrique l'installateur et le publie dans Releases.
param([Parameter(Mandatory = $true)][string]$Version)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
if ($Version -notmatch '^\d+\.\d+\.\d+$') { throw "Version attendue sous la forme 0.3.0" }
if (-not (Test-Path "notes\$Version.md")) { throw "Écris d'abord notes\$Version.md" }
if (git tag --list "v$Version") { throw "La version $Version est déjà publiée." }
if ((git branch --show-current) -ne "main") { throw "Passe sur la branche main." }
$py = if (Test-Path ".venv\Scripts\python.exe") { ".venv\Scripts\python.exe" } else { "python" }

$init = "src\finanza\__init__.py"
$txt = [IO.File]::ReadAllText((Join-Path $root $init))
[IO.File]::WriteAllText((Join-Path $root $init), ($txt -replace '__version__ = ".+?"', "__version__ = `"$Version`""))
& $py outils\journal.py; if ($LASTEXITCODE) { throw "CHANGELOG" }
& $py outils\garde.py; if ($LASTEXITCODE) { throw "Garde-fou" }
$tmp = Join-Path ([IO.Path]::GetTempPath()) "finanza-publier-$PID"
& $py -m pytest -q -p no:cacheprovider --basetemp $tmp tests; $code = $LASTEXITCODE
Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
if ($code) { throw "Tests en échec : rien n'est publié." }

git add -A
git diff --cached --quiet
if ($LASTEXITCODE) {                                                  # tout peut être déjà enregistré
    git commit -q -m "$Version : $((Get-Content "notes\$Version.md" -TotalCount 1 -Encoding UTF8).Trim())"
    if ($LASTEXITCODE) { throw "Commit" }
}
git push -q; if ($LASTEXITCODE) { throw "Push" }
git tag "v$Version"; git push -q origin "v$Version"; if ($LASTEXITCODE) { throw "Étiquette" }
Write-Host "Version $Version envoyée. GitHub fabrique l'installateur (5 min environ) :"
Write-Host "https://github.com/Charly-IT/Finanza-public/actions"
