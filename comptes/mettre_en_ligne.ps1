# Met en ligne le serveur de comptes sur ton compte Cloudflare gratuit. A lancer toi-meme :
#   powershell -ExecutionPolicy Bypass -File D:\Finanza-public\comptes\mettre_en_ligne.ps1
# Peut etre relance sans risque : la base existante est gardee.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$env:WRANGLER_SEND_METRICS = "false"
function Wr { & npx.cmd wrangler @args; if ($LASTEXITCODE) { throw "Arret : wrangler $($args -join ' ')" } }
function Hex([int]$n) { $b = New-Object byte[] $n; $g = [Security.Cryptography.RandomNumberGenerator]::Create(); $g.GetBytes($b); -join ($b | ForEach-Object { $_.ToString("x2") }) }

if (-not (Test-Path node_modules)) { & npm.cmd ci --no-fund; if ($LASTEXITCODE) { throw "npm" } }
Write-Host "1/5 Connexion a Cloudflare (ton navigateur s'ouvre)"
Wr login
Write-Host "2/5 Base de donnees"
function Base { ((& npx.cmd wrangler d1 list --json | Out-String | ConvertFrom-Json) | Where-Object { $_.name -eq "finanza-comptes" } | Select-Object -First 1).uuid }
$id = Base
if (-not $id) { Wr d1 create finanza-comptes --location weur; $id = Base }
if (-not $id) { throw "Base introuvable" }
$f = Join-Path $PSScriptRoot "wrangler.toml"
$t = [IO.File]::ReadAllText($f) -replace 'database_id = ".*?"', "database_id = `"$id`""
[IO.File]::WriteAllText($f, $t)
Wr d1 execute finanza-comptes --remote --yes --file schema.sql
Write-Host "3/5 Mise en ligne"
Wr deploy
Write-Host "4/5 Secrets"
$code = Hex 12
@{ SECRET = (Hex 32); CODE_ADMIN = $code } | ConvertTo-Json -Compress | & npx.cmd wrangler secret bulk
if ($LASTEXITCODE) { throw "Secrets" }
Write-Host ""
Write-Host "5/5 Termine. Ouvre l'adresse https://...workers.dev affichee plus haut, suivie de /admin"
Write-Host "Code d'installation (ne le donne a personne, meme pas a Claude) : $code"
Write-Host "Il sert une seule fois, a creer ton compte admin. Choisis ton mot de passe dans la page."
