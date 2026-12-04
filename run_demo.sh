#!/usr/bin/env bash
# MediScan AI demo (macOS / Linux).  ./run_demo.sh [--reset]
#   - creates .venv, installs requirements, creates .env, loads the demo data (first run or --reset)
#   - serves app + API on http://127.0.0.1:8000 (this computer only; MEDISCAN_HOST=0.0.0.0 to open it to the
#     network - everyone on it can then sign in with the demo passwords)
# OCR: if ocr_server (Unlimited-OCR) answers at MEDISCAN_OCR_URL it is used, otherwise Tesseract
# (install it: brew install tesseract  /  sudo apt install tesseract-ocr).
set -e
cd "$(dirname "$0")"
PY=${PYTHON:-python3}
HOST=${MEDISCAN_HOST:-127.0.0.1}
PORT=${MEDISCAN_PORT:-8000}
[ -d .venv ] || $PY -m venv .venv
. .venv/bin/activate
pip install -q -r requirements.txt
[ -f .env ] || python scripts/init_env.py
command -v tesseract >/dev/null || echo "note: Tesseract not found - fine if the Unlimited-OCR server is running"
mkdir -p data
cd backend
if [ "$1" = "--reset" ]; then
  python -m app.seed --reset
else
  python -m app.seed --if-empty    # loads the demo only into an empty database (SQLite or PostgreSQL)
fi
echo "Open http://127.0.0.1:$PORT  (doctor@ / reviewer@ / admin@mediscan.local, patient@mediscan.local - password mediscan123)"
exec uvicorn app.main:app --host "$HOST" --port "$PORT"
