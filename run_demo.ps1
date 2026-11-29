# MediScan AI demo (Windows PowerShell).  .\run_demo.ps1 [-Reset]
# Creates .venv, installs requirements, creates .env, loads demo data (first run or -Reset), serves http://127.0.0.1:8000
# OCR: uses the Unlimited-OCR server (ocr_server\server.py) when it answers at MEDISCAN_OCR_URL, else Tesseract
# (install from https://github.com/UB-Mannheim/tesseract/wiki and add it to PATH).
param([switch]$Reset)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Test-Path .venv)) { python -m venv .venv }
& .\.venv\Scripts\python.exe -m pip install -q -r requirements.txt
if (-not (Test-Path .env)) { & .\.venv\Scripts\python.exe scripts\init_env.py }
Set-Location backend
if ($Reset -or -not (Test-Path ..\data\mediscan.db)) {
  New-Item -ItemType Directory -Force ..\data | Out-Null
  & ..\.venv\Scripts\python.exe -m app.seed --reset
}
Write-Host "Open http://127.0.0.1:8000  (doctor@ / reviewer@ / admin@mediscan.local, patient@mediscan.local - password mediscan123)"
& ..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
