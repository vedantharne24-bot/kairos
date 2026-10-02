# One-time local setup for Windows PowerShell.
#   ./scripts/setup.ps1            # install, train (if needed), create + seed the SQLite database
#   ./scripts/setup.ps1 -Reset     # also wipe and reseed the database
param([switch]$Reset)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path ".venv")) {
  Write-Host "[kairos] creating virtual environment"
  python -m venv .venv
}
$py = Join-Path $root ".venv\Scripts\python.exe"
& $py -m pip install --upgrade pip --quiet

Write-Host "[kairos] installing backend + ML dependencies"
Push-Location backend
& $py -m pip install -r requirements-dev.txt --quiet
if (-not (Test-Path ".env")) {
  Copy-Item ".env.example" ".env"
  $secret = & $py -c "import secrets; print(secrets.token_urlsafe(48))"
  (Get-Content ".env") -replace "^JWT_SECRET=.*", "JWT_SECRET=$secret" | Set-Content ".env" -Encoding utf8
  Write-Host "[kairos] created backend/.env with a random JWT_SECRET"
}
Pop-Location

if (-not (Get-ChildItem "ml/models" -Recurse -Filter "model.joblib" -ErrorAction SilentlyContinue)) {
  Write-Host "[kairos] training the model (about a minute)"
  Push-Location ml
  & $py -m kairos_ml.training.train --version kairos-v1.0.0
  Pop-Location
}

Push-Location backend
if ($Reset -and (Test-Path "kairos.db")) { Remove-Item "kairos.db*" -Force }
Write-Host "[kairos] migrating database"
& $py -m app.cli init-db
Write-Host "[kairos] seeding demo data (skipped if users exist)"
& $py -m app.cli seed
Pop-Location

Write-Host "[kairos] installing frontend dependencies"
Push-Location frontend
npm install --no-fund --no-audit
Pop-Location

Write-Host "`n[kairos] done. Start everything with ./scripts/dev.ps1"
