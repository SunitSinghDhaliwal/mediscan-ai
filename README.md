# MediScan AI

Reads scanned medical papers (handwritten encounter forms, prescriptions, lab reports, discharge
summaries, hospital bills, claim forms) and turns them into a checked patient record, clinical alerts
and insurance claims that are verified against Indian (IRDAI) health-insurance rules.

Capstone project CPG 36, Thapar Institute of Engineering and Technology.

**Three people use it:**

- **Doctor:** sees what changed (allergy clashes, drug interactions, worrying lab trends), with the scan
  each value came from. Signs off every paper before it reaches the record.
- **Insurance reviewer (TPA desk):** sees a claim already checked against the policy, the payable amount
  worked out line by line, and every problem next to the scan that shows it.
- **Patient:** sees where their claim is and which paper is still missing, and can photograph it.

**Picking up the project?** Read [docs/HANDOVER.md](docs/HANDOVER.md) first, then
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/INSURANCE_AND_TESTING.md](docs/INSURANCE_AND_TESTING.md).

## Run the demo

### On a laptop (macOS or Linux)

Needs Python 3.10+ and Tesseract (`brew install tesseract` or `sudo apt install tesseract-ocr`).

```bash
./run_demo.sh            # first run: venv, packages, .env, demo data (about 4 minutes), then the server
./run_demo.sh --reset    # rebuild the demo data from scratch
```

Open http://127.0.0.1:8000 (the app listens on this computer only; `MEDISCAN_HOST=0.0.0.0` opens it to the
network, where anyone could then use the demo passwords). `MEDISCAN_HTTPS=1 ./run_demo.sh` serves
https://127.0.0.1:8000 instead, with a self-signed certificate (the browser asks you to accept it once). The demo
data is loaded on the first run and kept after that. The front page has a **Try the demo** button. The sign-in page has one-click
demo accounts (all passwords are `mediscan123`):

| Account | Who |
|---|---|
| doctor@mediscan.local | Dr. Navneet Kaur, clinician |
| reviewer@mediscan.local | Rohit Bansal, insurance reviewer |
| patient@mediscan.local | A patient whose claim is waiting on a paper |
| admin@mediscan.local | Administrator (users, audit log, OCR status) |

### On Windows

Same thing in PowerShell: `.\run_demo.ps1` (install Tesseract from the UB-Mannheim build and make sure
`tesseract.exe` is on PATH).

### With Unlimited-OCR on the GPU machine

Unlimited-OCR is the main OCR engine; Tesseract is the fallback. The app checks
`MEDISCAN_OCR_URL` (default `http://127.0.0.1:8001`) and uses the GPU server whenever it answers.

1. In the Python environment where Unlimited-OCR already works:

   ```powershell
   pip install -r ocr_server\requirements.txt
   $env:UNLIMITED_OCR_MODEL = "F:\OCR-Capstone\UnlimitedOCR"    # folder with the model weights
   python ocr_server\server.py                                   # serves http://127.0.0.1:8001
   ```

2. In a second terminal: `.\run_demo.ps1 -Reset`. The demo data is read by Unlimited-OCR this time.
   The side menu shows **Reading with Unlimited-OCR on GPU** when it's connected.

If the GPU server runs on another machine, start it with `OCR_HOST=0.0.0.0` and set
`MEDISCAN_OCR_URL=http://<that-ip>:8001` in `.env`. A page that takes longer than `MEDISCAN_OCR_TIMEOUT_S`
(300 s) is read with Tesseract instead, and the server itself stops generating a page after `OCR_MAX_SECONDS`
(180 s), so one bad page can't hold the GPU.

**Saved GPU results.** Earlier Unlimited-OCR runs (for example from Kaggle, see `kaggle/`) can be
imported with `python scripts/import_kaggle_ocr.py <ocr output folder> --images demo/data` (on the GPU
machine, `python scripts/ocr_batch.py` produces that folder from the running server). They are
stored by the file's SHA-256, so when the same scan is uploaded on a laptop, the app shows the GPU
reading without a GPU.

## A five-minute demo script

1. **Front page:** how a handwritten value becomes a saved one, and why it asks a person when it isn't sure.
2. **Doctor, Today:** the top patient has a penicillin allergy on her intake form and was prescribed
   Augmentin. Both scans are shown with the values circled.
3. **Papers to check:** open an encounter form. Every value read is boxed on the scan (blue read,
   orange check, red hard to read). Select one to see "on the paper" next to "saved as", fix it. The
   sign-off button stays locked ("Check N more to sign off") until every orange and red value is checked.
4. **Upload:** drop a new scan and watch it get read live.
5. **Reviewer, Claims to decide:** open a flagged claim. Each finding is a sentence with the bill and
   discharge summary snippets. Below it, the hospital bill becomes the payable amount, deduction by
   deduction (non-payable items, room-rent cap, co-pay). Ask the hospital for a paper; the message is
   pre-written.
6. **Patient:** sign in as patient@mediscan.local. The claim says which paper is missing; add it and
   send the claim again.
7. **Policy rules** (reviewer menu): the waiting periods, exclusions and non-payable items being checked.

## How well it reads

All numbers are on synthetic papers generated with known answers (`mediscan/synth`), because the
original dataset's labels were broken. Results are in `eval/results/`.

The Unlimited-OCR column is still empty: the model runs on a separate GPU machine and hasn't been measured
yet. The commands that fill it are in [docs/INSURANCE_AND_TESTING.md](docs/INSURANCE_AND_TESTING.md).

| Test | Tesseract (CPU) | Unlimited-OCR (GPU) |
|---|---|---|
| Encounter forms, fields read exactly (40 forms, 5 handwriting fonts) | 59.0% | not measured yet |
| Encounter forms, checkboxes | 97.8% adult, 100% child | same (read from pixels, not OCR) |
| Intake forms, tick boxes found and read without a template (6 forms, 66 answers) | 66 of 66 | same (read from pixels, not OCR) |
| Typed documents, type detected (77 papers) | 100% | not measured yet |
| Typed documents, key fields correct | 93.1% | not measured yet |
| Claim problems caught (30 claims, 29 planted problems) | 26 of 29 (the 2 missed bill totals were still sent to a person as "rows couldn't be read") | not measured yet |
| Claim problems caught when the reading is perfect | 29 of 29, no false alarms, all clean claims pass | (no OCR involved) |
| Faded scan (lab report washed out to grey), result rows read | 10 of 10 with contrast correction, 0 without | not measured yet |
| Processing time per paper, median / p90 (157 demo papers, laptop CPU) | 1.8 s / 6.6 s | not measured yet |

Handwriting is where Tesseract struggles; that is why every value under 80% confidence goes to a
person, and why Unlimited-OCR is the main engine.

```bash
python -m mediscan.synth.generate --out data/synthetic --forms 0 --patients 20 --claims 30
python -m mediscan.synth.generate --out data/eval_claims --forms 0 --patients 0 --claims 30
python eval/eval_forms.py --data demo/data/forms                       # add --engine unlimited on the GPU machine
python eval/eval_docs.py                                               # add --engine unlimited on the GPU machine
python eval/eval_claims.py --data data/eval_claims/claims --engine tesseract     # or --engine unlimited
python eval/eval_claims.py --data data/eval_claims/claims --engine truth   # rules alone, perfect reading
python eval/eval_latency.py                                            # time per stage; --engine unlimited --url ...
```

**OCR benchmark and app test set:** 4,000 synthetic pages (22 document kinds, 9 capture conditions from
flatbed scans to WhatsApp forwards and faxes, full transcriptions). It compares Unlimited-OCR with PaddleOCR
and checks that the app copes with every kind of upload. See [docs/OCR_BENCHMARK.md](docs/OCR_BENCHMARK.md).

```bash
python -m mediscan.synth.ocrbench --out data/ocr_bench --n 4000 --workers 8
python eval/ocr_bench.py run --engine paddle --subset smoke             # also: --engine unlimited / tesseract
python eval/ocr_bench.py score --engines unlimited paddle --subset smoke
python eval/app_smoke.py --subset smoke --engine tesseract              # every kind of page through the app
```

## How it works

```
scan ─► SHA-256 checked ─► stored encrypted
     ─► deskew, contrast correction for faded scans ─► OCR (Unlimited-OCR on GPU, else Tesseract)
     ─► what kind of paper is it? (printed headings)
     (PDFs: every page, up to 10, stacked into one image)
     ─► forms: match the printed labels to a reference layout, read each value zone and each tick box
        documents: label: value pairs, sections and tables (medicines, lab results, bill rows);
                   tick boxes found on the page and read from pixels (intake forms)
     ─► validate and repair (dates, BP, phone, ICD-10, drug and lab names) ─► confidence per value
     ─► optional: BioClinicalBERT (on this computer) checks drug, allergy and diagnosis terms
     ─► below 80%: a person checks it ─► signed off ─► patient record ─► clinical alerts and pattern flags
claim papers ─► the same reading ─► cross-checks between papers + IRDAI policy rules
             ─► score, payable amount, findings ─► incomplete / manual review / ready ─► reviewer decides
```

| Folder | What's in it |
|---|---|
| `mediscan/ocr` | Unlimited-OCR client and output parser, Tesseract wrapper |
| `mediscan/extract` | image clean-up, form registration, document parsers, validators, the engine, the optional BioClinicalBERT check |
| `mediscan/clinical` | allergy, interaction, vitals, lab-trend and diagnostic-pattern alerts |
| `mediscan/insurance` | IRDAI rules (`rules.py`) and the claim checker |
| `mediscan/synth` | synthetic forms, clinical papers and insurance claims with full ground truth |
| `backend` | FastAPI: login and roles, encrypted storage, OCR job queue, live updates, claims, audit log |
| `frontend` | React app (built copy in `frontend/dist`, served by the backend) |
| `ocr_server` | Unlimited-OCR as an HTTP service for the GPU machine (`reference/`: the team's known-good script) |
| `scripts` | `.env` setup, batch OCR against the GPU server, importing saved GPU results, DDInter download |
| `eval` | accuracy and timing tests |
| `kaggle` | running Unlimited-OCR on Kaggle GPUs |
| `demo/data` | the papers loaded by the demo |

### Where the insurance rules come from

- **Claim papers** follow the standard IRDAI claim form (Part A by the insured, Part B by the hospital)
  and the document checklist insurers ask for.
- **Waiting periods:** IRDAI Master Circular on Health Insurance Products (29 May 2024): pre-existing
  diseases and specific conditions are capped at 36 months, moratorium 60 months, plus the usual 30-day
  initial wait.
- **Non-payable items:** IRDAI's list of non-medical items from the standardisation guidelines.
- **Room-rent caps, proportional deduction and co-pay** are typical values from retail policy wordings,
  set per plan in `mediscan/insurance/rules.py`.

All claim papers in the demo are synthetic. No real patient data is used.

## Development

```bash
pip install -r requirements.txt
cd frontend && npm install && npm run dev      # http://localhost:5173, proxies /api to :8000
cd backend && uvicorn app.main:app --reload    # API on :8000, docs at /docs
python -m mediscan.synth.generate --out data/synthetic --forms 200 --patients 20 --claims 30
```

Tests: `python -m pytest tests` (engine, intake forms, preprocessing, alerts and patterns, claim checker,
optional BioClinicalBERT check; 90 tests, plus the OCR benchmark's own in `tests/test_ocrbench.py`) and
`cd backend && python -m pytest` (API; 21 tests). PostgreSQL instead of SQLite: `docker compose up -d`, then set
`MEDISCAN_DATABASE_URL=postgresql+psycopg://mediscan:mediscan@localhost:5432/mediscan` in `.env`.

## Design notes

- **Encryption at rest:** patient identifiers, OCR text, extracted values and uploaded files are
  AES-256-GCM encrypted with `MEDISCAN_DATA_KEY` (in `.env`, never committed). Back that key up:
  without it the stored records can't be decrypted.
- **Roles:** admins manage accounts; clinicians upload, check and see all patients; insurance reviewers
  see claims and their papers; patients see only their own record and claims. Every sign-in, view,
  upload, edit and decision is in the audit log.
- **Nothing is trusted blindly:** a value enters the record only after a person signs off the paper, a paper
  can't be signed off while any value read with under 80% confidence is unchecked, and a flagged claim can't
  be decided without a written reason.
- **Integrity:** the browser computes each file's SHA-256 before upload and the server rejects a file whose hash
  doesn't match; every stored file is re-hashed whenever it is read, and admins can re-check the whole store
  (`POST /api/system/verify-files`).
- **Nothing leaves the device:** MediScan calls no external API. OCR runs on this computer (Tesseract) or on
  your own GPU machine (Unlimited-OCR, `ocr_server/`); there is no cloud service.
- **Optional BioClinicalBERT check (off by default):** `MEDISCAN_CLINICAL_BERT=true` checks drug, allergy and
  diagnosis terms the dictionary doesn't know and flags OCR garble for a person to look at. It runs on the
  laptop's CPU (about 65 ms per term). Set up once with `pip install -r requirements-ai.txt` and
  `python scripts/fetch_models.py`; after that it works offline. See docs/ARCHITECTURE.md section 5b.
- **OCR jobs** run one at a time (the model owns the GPU), survive restarts, and report progress live.
- **Drug interactions:** a curated list of 13 important pairs (with explanations) is always checked. Run
  `python scripts/fetch_datasets.py` once to add DDInter's major and moderate interactions (over 120,000
  pairs); the files aren't committed because DDInter's terms don't allow redistribution. DDInter's public
  download lacks pairs where both drugs are cardiovascular, which the curated list covers.
