# MediScan AI demo (Windows PowerShell).  .\run_demo.ps1 [-Reset]
# Creates .venv, installs requirements, creates .env, loads demo data (first run or -Reset), serves the app.
# Listens on http://127.0.0.1:8000 (this computer only). To open it to the network: $env:MEDISCAN_HOST = "0.0.0.0"
# (everyone on that network can then sign in with the demo passwords).
# HTTPS: $env:MEDISCAN_HTTPS = "1" (self-signed certificate from scripts\make_cert.py, or your own via
# MEDISCAN_SSL_CERTFILE / MEDISCAN_SSL_KEYFILE).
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
$Scheme = "http"
$TlsArgs = @()
if ($env:MEDISCAN_HTTPS -eq "1" -or $env:MEDISCAN_SSL_CERTFILE) {
  $Cert = if ($env:MEDISCAN_SSL_CERTFILE) { $env:MEDISCAN_SSL_CERTFILE } else { "..\data\tls\cert.pem" }
  $Key = if ($env:MEDISCAN_SSL_KEYFILE) { $env:MEDISCAN_SSL_KEYFILE } else { "..\data\tls\key.pem" }
  if (-not $env:MEDISCAN_SSL_CERTFILE) { & ..\.venv\Scripts\python.exe ..\scripts\make_cert.py --if-missing }
  $TlsArgs = @("--ssl-certfile", $Cert, "--ssl-keyfile", $Key)
  $Scheme = "https"
}
Write-Host "Open ${Scheme}://127.0.0.1:$Port  (doctor@ / reviewer@ / admin@mediscan.local, patient@mediscan.local - password mediscan123)"
& ..\.venv\Scripts\python.exe -m uvicorn app.main:app --host $HostAddr --port $Port @TlsArgs
