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

Needs Python 3.11+ and Tesseract (`brew install tesseract` or `sudo apt install tesseract-ocr`).

```bash
./run_demo.sh            # first run: venv, packages, .env, demo data (about 4 minutes), then the server
./run_demo.sh --reset    # rebuild the demo data from scratch
```

Open http://127.0.0.1:8000. The front page has a **Try the demo** button. The sign-in page has one-click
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

If the GPU server runs on another machine, set `MEDISCAN_OCR_URL=http://<that-ip>:8001` in `.env`.

**Saved GPU results.** Earlier Unlimited-OCR runs (for example from Kaggle, see `kaggle/`) can be
imported with `python scripts/import_kaggle_ocr.py <ocr output folder> --images demo/data`. They are
stored by the file's SHA-256, so when the same scan is uploaded on a laptop, the app shows the GPU
reading without a GPU.

## A five-minute demo script

1. **Front page:** how a handwritten value becomes a saved one, and why it asks a person when it isn't sure.
2. **Doctor, Today:** the top patient has a penicillin allergy on her intake form and was prescribed
   Augmentin. Both scans are shown with the values circled.
3. **Papers to check:** open an encounter form. Every value read is boxed on the scan (blue read,
   orange check, red hard to read). Select one to see "on the paper" next to "saved as", fix it, sign off.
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

| Test | Tesseract (CPU) | Unlimited-OCR (GPU) |
|---|---|---|
| Encounter forms, fields read exactly (40 forms, 5 handwriting fonts) | 59.0% | run `eval/eval_forms.py --ocr-dir ...` after importing |
| Encounter forms, checkboxes | 97.8% adult, 100% child | same (read from pixels, not OCR) |
| Typed documents, type detected (77 papers) | 100% | |
| Typed documents, key fields correct | 93.1% | |
| Claim problems caught (30 claims, 29 planted problems) | 26 of 29 (the 2 missed bill totals were still sent to a person as "rows couldn't be read") | |
| Claim problems caught when the reading is perfect | 29 of 29, no false alarms, all clean claims pass | |

Handwriting is where Tesseract struggles; that is why every value under 80% confidence goes to a
person, and why Unlimited-OCR is the main engine.

```bash
python eval/eval_forms.py --data demo/data/forms                       # Tesseract
python eval/eval_forms.py --data demo/data/forms --ocr-dir ocr_cache/unlimited_by_path/forms
python eval/eval_docs.py
python -m mediscan.synth.generate --out data/eval_claims --forms 0 --patients 0 --claims 30
python eval/eval_claims.py --data data/eval_claims/claims --engine tesseract
python eval/eval_claims.py --data data/eval_claims/claims --engine truth   # rules alone, perfect reading
```

## How it works

```
scan ─► deskew + clean up ─► OCR (Unlimited-OCR on GPU, else Tesseract)
     ─► what kind of paper is it? (printed headings)
     ─► forms: match the printed labels to a reference layout, read each value zone and each tick box
        documents: label: value pairs, sections and tables (medicines, lab results, bill rows)
     ─► validate and repair (dates, BP, phone, ICD-10, drug and lab names) ─► confidence per value
     ─► below 80%: a person checks it ─► signed off ─► patient record ─► clinical alerts
claim papers ─► the same reading ─► cross-checks between papers + IRDAI policy rules
             ─► score, payable amount, findings ─► incomplete / manual review / ready ─► reviewer decides
```

| Folder | What's in it |
|---|---|
| `mediscan/ocr` | Unlimited-OCR client and output parser, Tesseract wrapper |
| `mediscan/extract` | image clean-up, form registration, document parsers, validators, the engine |
| `mediscan/clinical` | allergy, interaction, vitals and lab-trend alerts |
| `mediscan/insurance` | IRDAI rules (`rules.py`) and the claim checker |
| `mediscan/synth` | synthetic forms, clinical papers and insurance claims with full ground truth |
| `backend` | FastAPI: login and roles, encrypted storage, OCR job queue, live updates, claims, audit log |
| `frontend` | React app (built copy in `frontend/dist`, served by the backend) |
| `ocr_server` | Unlimited-OCR as an HTTP service for the GPU machine |
| `eval` | accuracy tests |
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

Tests: `python -m pytest tests` (parsers) and `cd backend && python -m pytest` (API).

## Design notes

- **Encryption at rest:** patient identifiers, OCR text, extracted values and uploaded files are
  AES-256-GCM encrypted with `MEDISCAN_DATA_KEY` (in `.env`, never committed). Back that key up:
  without it the stored records can't be decrypted.
- **Roles:** admins manage accounts; clinicians upload, check and see all patients; insurance reviewers
  see claims and their papers; patients see only their own record and claims. Every sign-in, view,
  upload, edit and decision is in the audit log.
- **Nothing is trusted blindly:** a value enters the record only after a person signs off the paper,
  and a flagged claim can't be decided without a written reason.
- **OCR jobs** run one at a time (the model owns the GPU), survive restarts, and report progress live.
- **Drug interactions:** DDInter covers only some drug groups, so a small curated list adds the
  clinically important cardiovascular ones.
