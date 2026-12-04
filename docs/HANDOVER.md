# MediScan AI: handover

Start here. This file tells you what the project is, what works today, how to run it, and what is
left. Two companion files go deeper:

- [ARCHITECTURE.md](ARCHITECTURE.md): how a scan becomes a record, every module, the database, the API, the frontend.
- [INSURANCE_AND_TESTING.md](INSURANCE_AND_TESTING.md): the claim rules and scoring, and how accuracy was measured.

Capstone project CPG 36, Thapar Institute of Engineering and Technology. Repository:
`github.com/SunitSinghDhaliwal/mediscan-ai` (branches `main` and `mediscan-complete`). The project started
in the team's `RamitJoshi41/emr-form-parser` repo; its day-1 parser (`emr_parser/`) has since been replaced
by `mediscan/` and removed from here.

## What it does

MediScan reads scanned medical papers (handwritten encounter forms, intake forms, prescriptions, lab
reports, discharge summaries, hospital bills, claim forms, policy schedules) and turns them into:

1. **A patient record** that a doctor has checked: medicines, allergies, diagnoses, lab results, vitals.
2. **Clinical alerts**: allergy clashes, drug interactions, abnormal or worsening lab results, worrying vitals.
3. **Insurance claims checked against Indian (IRDAI) rules**: missing papers, mismatched names or dates,
   waiting periods, exclusions, room-rent caps, non-payable items, duplicate bills, and the payable amount
   worked out line by line.

Four roles sign in: **clinician**, **insurance reviewer** (TPA desk), **patient**, **admin**.

## Status

| Area | State | Notes |
|---|---|---|
| Upload, OCR, document type detection | Working | Unlimited-OCR on a GPU, Tesseract on CPU as automatic fallback |
| Multi-page PDFs | Working | Every page read (up to 10) and stacked into one image for review |
| Form reading (2 encounter-form templates) | Working | Template registration plus per-field zones; tick boxes read from pixels |
| Typed documents (prescription, lab, discharge, bill, receipt, claim form, policy, intake) | Working | |
| Tick boxes on intake forms | Working | Found on the page (no template needed); US (MM/DD) and Indian (DD/MM) layouts |
| Validation and repair (dates, BP, phone, ICD-10, drug names) | Working | |
| Confidence per value, review queue, sign-off | Working | Below 0.80 goes to a person; sign-off is refused until each of those is checked |
| Patient matching by name and date of birth | Working | Unmatched papers wait for a person to pick the patient |
| Patient record, alerts, lab trends, medicine timeline | Working | |
| Drug interactions | Working | Curated list always; DDInter's major/moderate pairs too once `scripts/fetch_datasets.py` has run |
| Insurance claims: build, check, score, decide, notify | Working | Full lifecycle with events and audit |
| Encrypted storage (AES-256-GCM), roles, audit log | Working | |
| Live updates (WebSocket), notification bell | Working | |
| React frontend, every screen | Working | Built copy committed in `frontend/dist`, no Node needed to run |
| Unlimited-OCR on the teacher's GPU (A6000) | Ready, not re-run since the last changes | `ocr_server/server.py`, see "GPU machine" below. Generation is now capped per page (`OCR_MAX_SECONDS`, `OCR_MAX_LENGTH`); untested on the A6000 |
| Accuracy numbers with Unlimited-OCR | Not measured | Needs the GPU machine; exact commands in INSURANCE_AND_TESTING.md |
| Unlimited-OCR on Kaggle T4 | Partly working | fp16 on T4 garbles some pages (see Known issues) |
| Integrity: SHA-256 checked at upload (browser hash) and on every read | Working | `POST /api/system/verify-files` re-checks every stored file |
| Contrast correction for faded scans | Working | Only pages with low ink/paper contrast are changed |
| Diagnostic pattern alerts | Working | Diabetes, anaemia, kidney, lipids, thyroid, liver, sustained hypertension |
| HTTPS for the demo | Working, optional | `MEDISCAN_HTTPS=1`; self-signed certificate from `scripts/make_cert.py` |
| Per-stage timings, latency eval | Working | `eval/eval_latency.py`; Tesseract numbers in `eval/results/latency_tesseract.md` |
| BioClinicalBERT term check | Built, optional, off by default | Runs on the laptop CPU, offline after `scripts/fetch_models.py`; tested with the real model |
| No external APIs | Policy | Patient data must not leave the device: no cloud OCR or LLM services |

All 90 engine tests (plus the OCR benchmark's tests in `tests/test_ocrbench.py`) and 21 API tests pass (`python -m pytest tests`, `cd backend && python -m pytest`).

## Run it

### macOS or Linux laptop

Needs Python 3.10+ and Tesseract (`brew install tesseract` or `sudo apt install tesseract-ocr`).

```bash
git clone https://github.com/SunitSinghDhaliwal/mediscan-ai && cd mediscan-ai
./run_demo.sh            # venv, packages, .env with fresh keys, demo data (~4 min first time), server
./run_demo.sh --reset    # wipe and reload the demo data
```

Open http://127.0.0.1:8000. The server listens on this computer only. To show it on other devices on the
same network, start it with `MEDISCAN_HOST=0.0.0.0 ./run_demo.sh` (Windows: `$env:MEDISCAN_HOST = "0.0.0.0"`)
and remember that anyone on that network can then sign in with the demo passwords.

The demo data is loaded only into an empty database, so restarting keeps whatever was done in the app; use
`--reset` (`-Reset` on Windows) to start over. SQLite is the default. For PostgreSQL, `docker compose up -d`
starts one, then set `MEDISCAN_DATABASE_URL=postgresql+psycopg://mediscan:mediscan@localhost:5432/mediscan`
in `.env`.

### Windows

Install Tesseract (UB-Mannheim build) and put it on PATH, then `.\run_demo.ps1` (or `.\run_demo.ps1 -Reset`).

### GPU machine (Unlimited-OCR)

1. In the Python environment where Unlimited-OCR already runs:
   `pip install -r ocr_server/requirements.txt`, set `UNLIMITED_OCR_MODEL` to the weights folder,
   then `python ocr_server/server.py` (serves http://127.0.0.1:8001).
2. In another terminal, `run_demo` as above. With `MEDISCAN_OCR_BACKEND=auto` (the default in `.env`)
   the app uses the GPU server whenever it answers. The side menu shows which engine is reading.
3. If the GPU server is on another machine, set `MEDISCAN_OCR_URL=http://<ip>:8001` in `.env`, and start the
   server with `OCR_HOST=0.0.0.0` so it accepts connections from the network. The OCR server has no login,
   so do this only on a trusted network.

Seeding through the GPU takes roughly 10 to 15 minutes, so do it before a demo.

Server settings (environment variables, defaults in brackets): `OCR_MAX_SECONDS` (180) and `OCR_MAX_LENGTH`
(8192 tokens) stop a page that runs away; `OCR_NO_REPEAT_NGRAM` (0) set to 35 turns on the model card's
repetition guard if pages still loop; `OCR_MODE` (`base`) or `gundam` for dense small print. The app waits
`MEDISCAN_OCR_TIMEOUT_S` (300) for a page before reading it with Tesseract; keep it above `OCR_MAX_SECONDS`.
`ocr_server/reference/` holds the team's known-good `runScript.py` and a copy of the model code.

### Demo accounts (password `mediscan123`)

| Email | Role |
|---|---|
| doctor@mediscan.local | Clinician (Dr. Navneet Kaur) |
| reviewer@mediscan.local | Insurance reviewer (Rohit Bansal) |
| patient@mediscan.local | Patient whose claim is waiting on a missing paper |
| admin@mediscan.local | Admin |
| simran@patient.local etc. | Patients of the six clinical demo cases |

The sign-in page has one-click buttons for the first four.

## Five-minute demo

1. Front page, then **Try the demo**.
2. **Doctor → Today**: the top patient has a penicillin allergy on her intake form and was prescribed
   Augmentin. Both scan snippets are shown, circled.
3. **Papers to check**: open an encounter form. Boxes on the scan show every value read (blue read,
   orange check, red hard to read). Pick one to compare "on the paper" with "saved as", correct it, sign off.
4. **Upload**: drop a scan and watch it get read.
5. **Reviewer → Claims to decide**: open a flagged claim. Findings come with scan snippets; the bill
   becomes the payable amount deduction by deduction; ask the hospital for a paper (message pre-written).
6. **Patient**: the claim says which paper is missing; add it and send again.
7. **Reviewer → Policy rules**: the waiting periods, exclusions and non-payable items being checked.

## Known issues and limits

- **Tesseract on handwriting is weak**: about 59% of encounter-form fields read exactly. That is why
  anything under 0.80 confidence goes to a person, and why Unlimited-OCR is the main engine.
- **Unlimited-OCR on Kaggle's T4**: T4 has no bfloat16. In fp16 the model needs a patch
  (`masked_scatter_` gets a fp32 source; cast it) and then 7 of 10 test pages read well, 3 fell into
  repetition loops. fp32 doesn't fit in 16 GB. On an A6000/A100 with bfloat16 this doesn't happen.
  The app detects garbled output and re-reads that page with Tesseract automatically.
- Some versions of the model's `infer()` allow 32,768 new tokens whatever `max_length` says. The OCR server
  now enforces `OCR_MAX_LENGTH` and `OCR_MAX_SECONDS` on `generate()` itself, so a looping page ends and the
  GPU is free for the next one. This hasn't been run on the A6000 yet; check `GET /health` shows `max_seconds`.
- **Claim false alarms with Tesseract**: when bill rows are unread, the bill-total check is skipped and a
  "rows couldn't be read" warning is raised instead, which sends the claim to a person.
- All papers are synthetic. The original dataset's labels were broken and no real scans are available, so
  `mediscan/synth` generates forms, clinical papers and claims with full ground truth. Accuracy on real
  handwriting and real hospital layouts is unknown.
- Only two encounter-form layouts are known to the form reader; other forms are read as typed documents
  (label: value pairs), which works for printed forms but not for handwriting in boxes.
- Brand names resolve to generics only for the drugs in the curated catalog (`mediscan/synth/catalog.py`).
- SQLite is the default database. PostgreSQL works by setting `MEDISCAN_DATABASE_URL`.

## Next steps, roughly in order

1. On the GPU machine, follow `docs/GPU_MACHINE_TASKS.md`. In short: start `ocr_server/server.py`, check `/health`, run the demo once with `-Reset`, then run
   the three evals with `--engine unlimited` and fill the GPU column of the README table (exact commands in
   INSURANCE_AND_TESTING.md). Optionally save the readings into `ocr_cache/` for laptop demos.
   Then run the OCR benchmark (Unlimited-OCR vs PaddleOCR) and the app smoke test on the 4,000-image set, smoke
   subset first: see OCR_BENCHMARK.md.
2. Speed: deskew is about 1 s per page on a laptop (fine Hough search on the full page); running it on a
   half-size copy would likely cut that, but check the deskew tests and the evals before changing it.
3. Optional: more form templates (add a reference layout to `mediscan/extract/form_layouts.json`, built from a
   clean render, see ARCHITECTURE.md).
4. If de-identified real scans ever become available, run the evals on them; until then all numbers are on
   synthetic papers.

## House rules

- Never commit `.env`. It holds `MEDISCAN_SECRET_KEY` (signs logins) and `MEDISCAN_DATA_KEY` (decrypts
  every stored record and file). Losing the data key means losing the data.
- Don't change `main` directly; work on a branch and open a pull request.
- After changing the frontend, run `npm run build` in `frontend/` and commit `frontend/dist`, so demo
  machines don't need Node.
- Run both test suites before committing (`python -m pytest tests` and `cd backend && python -m pytest`).
