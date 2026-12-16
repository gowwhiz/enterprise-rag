$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (!(Test-Path ".venv\Scripts\python.exe")) {
    if (Get-Command py -ErrorAction SilentlyContinue) { py -3.12 -m venv .venv }
    else { python -m venv .venv }
    if ($LASTEXITCODE -ne 0) { throw "Install Python 3.12 and try again." }
}
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed." }
& $python -m app.models
if ($LASTEXITCODE -ne 0) { throw "Model download failed." }
Write-Host "Open http://127.0.0.1:8000 after the server starts."
& $python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
