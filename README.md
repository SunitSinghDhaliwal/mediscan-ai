# MediScan AI

Scanned medical documents → OCR (Baidu Unlimited-OCR) → structured patient records, clinical alerts
and a clinician / patient portal. Capstone project, CPG 36, TIET Patiala.

```
emr_parser/     OCR text -> structured fields (no dependencies; see emr_parser/README.md)
schemas/        field-mapping rules per form type
backend/        FastAPI API: auth, patients, documents, OCR job queue, live status (WebSocket)
ocr_server/     Unlimited-OCR as an HTTP service - runs on the GPU machine
scripts/        synthetic data, batch OCR, dataset download, .env setup
samples/        synthetic/ (generated scans + ground truth), ocr/ (OCR output of those scans)
datasets/       raw/ (downloaded, gitignored) + curated rule files
```

## Status

| Day | Part | State |
|---|---|---|
| 1 | Database, login (admin / clinician / patient), AES-256-GCM encryption, upload + SHA-256 de-duplication, OCR job queue, WebSocket status, audit log | done |
| 1 | OCR server, batch OCR, synthetic documents (4 types), dataset download | done |
| 2 | Document type detection, table extraction (prescriptions, labs), discharge-summary NER, confidence scores, patient matching, review API, drug normalisation, DDInter / allergy alerts | next |
| 3 | React dashboard (clinician + patient), lab trends, demo data, end-to-end run on the GPU machine | |
| later | Conversational assistant (LLM) | deferred |

## Running on the GPU desktop (Windows)

Needs Python 3.12 and PostgreSQL. Commands are for PowerShell, run from the repo root.

**1. Database** - either `docker compose up -d` (Docker Desktop), or install PostgreSQL for Windows and in `psql -U postgres`:

```sql
CREATE USER mediscan WITH PASSWORD 'mediscan';
CREATE DATABASE mediscan OWNER mediscan;
```

**2. Configuration** - creates `.env` with fresh keys. **Back up `MEDISCAN_DATA_KEY`**: without it the
stored records and files cannot be decrypted. Set `MEDISCAN_OCR_BACKEND=http` there on the GPU machine.

```powershell
python scripts\init_env.py
```

**3. OCR server** - in the Python environment where Unlimited-OCR already works:

```powershell
pip install -r ocr_server\requirements.txt
python ocr_server\server.py            # loads the model once, serves http://127.0.0.1:8001
```

**4. Backend**

```powershell
python -m venv backend\.venv
backend\.venv\Scripts\pip install -e . -e "backend[test]"
cd backend
.venv\Scripts\python -m app.cli create-user --role admin --email admin@mediscan.local --name "Admin"
.venv\Scripts\uvicorn app.main:app --host 127.0.0.1 --port 8000
```

API docs: http://127.0.0.1:8000/docs (click *Authorize*, log in with the admin email and password).

**5. Synthetic data and drug datasets**

```powershell
python scripts\gen_synthetic.py        # needs Pillow; 60 scan-like PNGs + ground truth in samples\synthetic
python scripts\ocr_batch.py            # OCR them all through ocr_server -> samples\ocr\*.md
python scripts\fetch_datasets.py       # DDInter + Indian medicine list (needs KAGGLE_API_TOKEN in .env)
```

On a laptop without the GPU, keep `MEDISCAN_OCR_BACKEND=files`: uploads are "OCR'd" by reading
`samples/ocr/<upload name>.md`, so everything else can be developed and demoed.

## Tests

```bash
backend/.venv/bin/python -m pytest tests             # parser
cd backend && .venv/bin/python -m pytest             # API (SQLite; set TEST_DATABASE_URL for Postgres)
```

## Design notes

- **Encryption at rest:** patient identifiers, raw OCR text, extracted values and uploaded files are
  AES-256-GCM encrypted with `MEDISCAN_DATA_KEY`. Clinical tables (medications, labs, ...) hold no
  identifiers, only a patient id, so they stay queryable. Patient search therefore decrypts names in the
  app - fine for a clinic; a large deployment would add a blind index.
- **Roles:** admin manages accounts; clinicians upload, review and see all patients; a patient sees only
  their own record and only reviewed (approved) documents. Every login, view, upload and edit is audited.
- **OCR jobs** run one at a time in the API process (the model owns the GPU), survive restarts
  (unfinished jobs are re-queued) and report progress over `/api/ws`.
- **Datasets:** DDInter publishes downloads for ATC groups A, B, D, H, L, P, R, V only, so interactions
  between two cardiovascular drugs are missing; a small curated file covers the clinically important ones.
