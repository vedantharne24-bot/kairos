# One-time local setup for Windows PowerShell.
#   ./scripts/setup.ps1            # install, train (if needed), create + seed both databases
#   ./scripts/setup.ps1 -Reset     # also wipe and reseed the college ERP and Kairos databases
#
# Two apps are set up: the demo college ERP (college/, port 8100 — Student Information System +
# Assignment Portal) and Kairos (backend/ + frontend/). Kairos imports its demo data from the college.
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

function New-Secret { & $py -c "import secrets; print(secrets.token_urlsafe(48))" }

Write-Host "[kairos] installing backend + ML dependencies"
Push-Location backend
& $py -m pip install -r requirements-dev.txt --quiet
if (-not (Test-Path ".env")) {
  Copy-Item ".env.example" ".env"
  $secret = New-Secret
  (Get-Content ".env") -replace "^JWT_SECRET=.*", "JWT_SECRET=$secret" | Set-Content ".env" -Encoding utf8
  Write-Host "[kairos] created backend/.env with a random JWT_SECRET"
}
Pop-Location

Write-Host "[college] installing the college ERP"
Push-Location college
& $py -m pip install -r requirements.txt --quiet
if (-not (Test-Path ".env")) {
  Copy-Item ".env.example" ".env"
  $secret = New-Secret
  (Get-Content ".env") -replace "^CAMPUS_SECRET_KEY=.*", "CAMPUS_SECRET_KEY=$secret" | Set-Content ".env" -Encoding utf8
  Write-Host "[college] created college/.env with a random CAMPUS_SECRET_KEY"
}
Write-Host "[college] loading the demo semester (skipped if it already exists)"
if ($Reset) { & $py -m campus.cli seed --reset } else { & $py -m campus.cli seed; $global:LASTEXITCODE = 0 }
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
Pop-Location

# Kairos's demo seed imports everything from the college's API, so the college must be running for it.
Write-Host "[kairos] starting the college ERP briefly to import the demo data"
$college = Start-Process -FilePath $py -ArgumentList "-m", "uvicorn", "campus.main:app", "--app-dir", "$root\college", "--port", "8100" -WorkingDirectory "$root\college" -PassThru -WindowStyle Hidden
try {
  $ready = $false
  foreach ($i in 1..60) {
    try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 "http://127.0.0.1:8100/health" | Out-Null; $ready = $true; break } catch { Start-Sleep -Seconds 1 }
  }
  if (-not $ready) { throw "The college ERP did not start on port 8100 (is something else using it?)" }
  Push-Location backend
  Write-Host "[kairos] seeding demo data from the college (skipped if users exist; ~2 minutes)"
  & $py -m app.cli seed
  $global:LASTEXITCODE = 0
  Pop-Location
} finally {
  Stop-Process -Id $college.Id -Force -ErrorAction SilentlyContinue
}

Write-Host "[kairos] installing frontend dependencies"
Push-Location frontend
npm install --no-fund --no-audit
Pop-Location

Write-Host "`n[kairos] done. Start everything with ./scripts/dev.ps1"
