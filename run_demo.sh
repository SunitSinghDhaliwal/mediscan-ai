#!/usr/bin/env bash
# MediScan AI demo (macOS / Linux).  ./run_demo.sh [--reset]
#   - creates .venv, installs requirements, creates .env, loads the demo data (first run or --reset)
#   - serves app + API on http://127.0.0.1:8000 (this computer only; MEDISCAN_HOST=0.0.0.0 to open it to the
#     network - everyone on it can then sign in with the demo passwords)
#   - MEDISCAN_HTTPS=1 serves https:// instead (self-signed certificate made by scripts/make_cert.py, or your
#     own: MEDISCAN_SSL_CERTFILE / MEDISCAN_SSL_KEYFILE)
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
SCHEME=http
TLS_ARGS=()
if [ "${MEDISCAN_HTTPS:-0}" = "1" ] || [ -n "$MEDISCAN_SSL_CERTFILE" ]; then
  CERT=${MEDISCAN_SSL_CERTFILE:-../data/tls/cert.pem}
  KEY=${MEDISCAN_SSL_KEYFILE:-../data/tls/key.pem}
  [ -n "$MEDISCAN_SSL_CERTFILE" ] || python ../scripts/make_cert.py --if-missing
  TLS_ARGS=(--ssl-certfile "$CERT" --ssl-keyfile "$KEY")
  SCHEME=https
fi
echo "Open $SCHEME://127.0.0.1:$PORT  (doctor@ / reviewer@ / admin@mediscan.local, patient@mediscan.local - password mediscan123)"
exec uvicorn app.main:app --host "$HOST" --port "$PORT" "${TLS_ARGS[@]}"
