# Starts the college ERP (:8100), the Kairos API (:8000) and the Kairos app (:5173) in three PowerShell windows.
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root ".venv\Scripts\python.exe"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root\college'; & '$py' -m uvicorn campus.main:app --reload --port 8100"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root\backend'; & '$py' -m uvicorn app.main:app --reload --port 8000"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root\frontend'; npm run dev"
Write-Host "Kairos app:      http://localhost:5173"
Write-Host "Kairos API docs: http://localhost:8000/docs"
Write-Host "College portals: http://localhost:8100   (Student Information System + Assignment Portal)"
