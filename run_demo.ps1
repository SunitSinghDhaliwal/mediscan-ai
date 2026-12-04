# MediScan AI demo (Windows PowerShell).  .\run_demo.ps1 [-Reset]
# Creates .venv, installs requirements, creates .env, loads demo data (first run or -Reset), serves the app.
# Listens on http://127.0.0.1:8000 (this computer only). To open it to the network: $env:MEDISCAN_HOST = "0.0.0.0"
# (everyone on that network can then sign in with the demo passwords).
# OCR: uses the Unlimited-OCR server (ocr_server\server.py) when it answers at MEDISCAN_OCR_URL, else Tesseract
# (install from https://github.com/UB-Mannheim/tesseract/wiki and add it to PATH).
param([switch]$Reset)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$HostAddr = if ($env:MEDISCAN_HOST) { $env:MEDISCAN_HOST } else { "127.0.0.1" }
$Port = if ($env:MEDISCAN_PORT) { $env:MEDISCAN_PORT } else { "8000" }
if (-not (Test-Path .venv)) { python -m venv .venv }
& .\.venv\Scripts\python.exe -m pip install -q -r requirements.txt
if (-not (Test-Path .env)) { & .\.venv\Scripts\python.exe scripts\init_env.py }
New-Item -ItemType Directory -Force data | Out-Null
Set-Location backend
if ($Reset) {
  & ..\.venv\Scripts\python.exe -m app.seed --reset
} else {
  & ..\.venv\Scripts\python.exe -m app.seed --if-empty   # loads the demo only into an empty database
}
Write-Host "Open http://127.0.0.1:$Port  (doctor@ / reviewer@ / admin@mediscan.local, patient@mediscan.local - password mediscan123)"
& ..\.venv\Scripts\python.exe -m uvicorn app.main:app --host $HostAddr --port $Port
