# MediScan AI: architecture

How a scanned page becomes checked data, and where each piece of code lives. Read
[HANDOVER.md](HANDOVER.md) first for status and run steps.

## The big picture

```
browser (React) ──HTTP/WebSocket──► FastAPI backend ──► job queue (one OCR job at a time)
                                         │                    │
                                         │                    ▼
                                         │          mediscan.extract.Engine
                                         │            1. load, deskew, clean up the image
                                         │            2. OCR: Unlimited-OCR server  ─or─  Tesseract
                                         │            3. classify the paper
                                         │            4. read it (form template or document parser)
                                         │            5. validate, repair, score confidence
                                         ▼
                              SQLite/PostgreSQL (encrypted columns) + encrypted files on disk
                                         │
                     sign-off by a person ─► patient record ─► clinical alerts
                     claim papers ────────► claim checker (IRDAI rules) ─► reviewer decision
```

The engine (`mediscan/`) has no web or database code and can be used on its own:

```python
from mediscan.extract.engine import Engine
result = Engine(ocr="auto").process(open("bill.jpg", "rb").read(), "bill.jpg").to_json()
```

## 1. Image preparation (`mediscan/extract/image.py`)

`load` decodes JPG/PNG/TIFF and the first page of PDFs (PyMuPDF), caps the long side at 2400 px.
`deskew` finds the dominant line angle with a Hough transform and rotates the page straight.
`enhance`, `remove_rules` (strip printed table lines before Tesseract), `snap_square` and
`ink_fraction` (used for tick boxes) live here too. `GET /api/documents/{id}/page` serves the same
deskewed image, so boxes drawn in the UI line up with the scan.

## 2. OCR (`mediscan/ocr/`)

- `base.py`: shared types. `Word(text, box, conf)`, `Line(words, block)`, `OcrPage(width, height, lines, engine, ms, raw)`.
- `unlimited.py`: client for `ocr_server/server.py`. Unlimited-OCR answers with blocks like
  `<|det|>table [x1, y1, x2, y2]<|/det|>...` on a 0 to 999 grid. `parse()` turns that into lines with
  pixel boxes; HTML tables and tab-separated tables become one line per row.
- `tesseract.py`: `pytesseract.image_to_data`, grouped into lines, neighbouring fragments on the same row merged.

**Choosing the engine (`Engine.page_ocr`)**, with `MEDISCAN_OCR_BACKEND`:

| Setting | Behaviour |
|---|---|
| `auto` (default) | Unlimited-OCR if `GET /health` answers, otherwise Tesseract. If the GPU call errors or times out (180 s), or the output looks garbled (fewer than 5 words, or under 20% distinct words), the page is re-read with Tesseract. The document records which engine read it, e.g. `tesseract (GPU OCR failed)`. |
| `unlimited` | GPU only; errors are not hidden. |
| `tesseract` | CPU only. |
| `files` | Reads prepared OCR text from `samples/ocr/<name>.md`. Used by the API tests. |

**Saved GPU results.** Before OCR, the engine looks for `ocr_cache/unlimited/<sha256>.json`. If the same
scan was read by Unlimited-OCR earlier (for example on Kaggle), that reading is reused, so a laptop can
show GPU-quality results. Import them with `scripts/import_kaggle_ocr.py`.

## 3. Classification (`Engine.classify`)

Printed headings and key phrases are fuzzy-matched (rapidfuzz) against a signature list per paper type:
`patient_encounter_form`, `encounter_form_child`, `intake`, `prescription`, `lab_report`,
`discharge_summary`, `hospital_bill`, `payment_receipt`, `claim_form`, `policy_schedule`. The score is kept
as `classification_conf`.

## 4a. Forms (`mediscan/extract/forms.py`, `register.py`)

The two encounter-form templates have a reference layout in `form_layouts.json`: printed anchor labels,
value zones and tick boxes, measured on a clean render from the generator.

1. **Register**: OCR'd printed labels are matched to the reference anchors, and a similarity transform
   (scale, rotation, shift) is fitted with outlier rejection. Fewer than 3 good anchors means plain scaling.
2. **Read values**: every reference zone is mapped onto the scan. With Tesseract, each zone is cropped and
   re-read on its own (rule lines removed, Otsu threshold, 2x upscale, psm 7 or 6, digit whitelist for
   numeric fields). With Unlimited-OCR, the words already inside the zone are used.
3. **Tick boxes**: the box is snapped to the actual printed square and the ink fraction inside it is
   measured; above 0.06 means ticked. No OCR involved, which is why checkboxes are 98 to 100% correct.

To add a template: render a clean copy with the generator, record anchors, zones and boxes into
`form_layouts.json`, and add its signature to the classifier.

## 4b. Typed documents (`mediscan/extract/documents.py`)

- `key_values`: `Label: value` pairs. A colon is required (so "Room" inside a sentence isn't taken as a
  label), with a short list of exceptions such as "Gross Total".
- `sections`: text under headings like "Diagnosis" or "Medications on discharge".
- Row parsers: `med_row` (name, strength, frequency like 1-0-1, duration), `lab_row` (test, value, unit,
  range, H/L flag), `BILL_ROW` (S.No., item, qty, rate, amount). Rows keep their box on the page.
- `PARSERS[doc_type]` builds each paper's fields and tables. The claim form is split at "PART B" so the
  hospital's half and the insured's half don't mix.

## 5. Validation and confidence (`mediscan/extract/validate.py`)

Each field has a kind (`date`, `bp`, `phone`, `pulse`, `temp`, `icd10`, `policy`, ...). `check(kind, raw)`
repairs typical misreads (O→0, l→1, S→5 in numbers; 1→I at the start of an ICD-10 code), checks ranges
and formats, and returns `(value, valid)`. `snap(value, vocab)` matches drug, allergen, condition and
provider names to `mediscan/clinical/vocab.py`. Confidence starts from the OCR confidence, is cut by 55%
for an invalid value and capped at 0.85 when a value was snapped to the dictionary. Anything under
**0.80** (`MEDISCAN_REVIEW_THRESHOLD`) is shown as "check this".

## 6. Backend (`backend/app/`)

FastAPI, SQLAlchemy 2, Pydantic 2.

| File | Purpose |
|---|---|
| `main.py` | App, routers, CORS, serves `frontend/dist` as the single-page app |
| `config.py` | Settings from `.env` (`MEDISCAN_*`) |
| `models.py` | Tables (below) |
| `security.py`, `deps.py` | bcrypt passwords, JWT, role checks (`CurrentUser`, `Reviewer`, `Admin`) |
| `crypto.py` | AES-256-GCM for encrypted columns and stored files |
| `jobs.py` | Background OCR queue; unfinished jobs are re-queued after a restart |
| `services/ocr.py` | Wraps the engine for the backend |
| `services/pipeline.py` | Runs a document through the engine and stores results; re-checks claims waiting on that document |
| `services/records.py` | Stores extraction, matches the patient, copies signed-off values into the record |
| `services/alerts.py` | Builds clinical alerts and attaches where on the scan each piece of evidence was read |
| `services/claims.py` | Collects a claim's papers, runs the checker, sets the state, notifies the patient |
| `seed.py` | `python -m app.seed --reset` loads `demo/data` |

**Tables**: `User`, `Patient`, `Document` (encrypted extraction and OCR text, status, confidence,
engine), `ExtractedField` (value, original, box, confidence, review status), `Medication`, `Allergy`,
`Diagnosis`, `LabResult`, `Vital`, `Claim`, `ClaimDocument`, `ClaimEvent`, `Notification`, `AuditLog`.

**Document states**: `queued → ocr_running → extracting → needs_review → approved` (or `failed`, with a retry).
**Claim states**: `draft → incomplete | under_review → docs_requested | approved | rejected`.

**API** (all under `/api`; interactive docs at `/docs`):

| Area | Endpoints |
|---|---|
| Auth | `POST /auth/login` (OAuth2 form, username = email), `GET /auth/me` |
| Patients | `GET /patients`, `POST /patients`, `GET /patients/overview`, `GET /patients/me`, `GET /patients/{id}` |
| Documents | `POST /documents` (multipart), `GET /documents`, `GET /documents/{id}`, `GET /documents/{id}/page`, `GET /documents/{id}/file`, `PATCH /documents/{id}` (link patient), `PATCH /documents/{id}/fields/{fid}`, `POST /documents/{id}/accept-all`, `POST /documents/{id}/approve`, `POST /documents/{id}/retry`, `POST /documents/{id}/reprocess`, `GET /documents/{id}/patient-prefill` |
| Claims | `POST /claims`, `GET /claims`, `GET /claims/{id}`, `POST /claims/{id}/documents`, `POST /claims/{id}/attach-existing`, `DELETE /claims/{id}/documents/{doc}`, `POST /claims/{id}/submit`, `POST /claims/{id}/revalidate`, `POST /claims/{id}/decision` |
| System | `GET /system/status`, `GET /system/rules`, `GET /notifications`, `POST /notifications/read`, `GET /audit` (admin), `GET/POST/PATCH /users` (admin) |
| Live | WebSocket `/api/ws` (document and claim events) |

**Who sees what**: clinicians and admins see all patients and papers; insurance reviewers see claims
(not drafts) and the papers attached to them; patients see only their own record (signed-off papers
only) and their own claims.

## 7. Clinical alerts (`mediscan/clinical/alerts.py`)

`run_all` checks allergy class clashes (penicillins, sulfonamides, NSAIDs, ...), a curated list of
drug interactions, vitals out of range (temperature in °F converted), critical lab values, rising or
falling lab trends over three results, and missing data (no allergy status recorded). Each alert carries
evidence (which medication, allergy or lab row, and which document), which the UI turns into scan snippets.

## 8. Frontend (`frontend/`)

React 18, Vite, react-router, recharts. Fonts are bundled (`@fontsource`), so it works offline.

| Path | Screen |
|---|---|
| `src/App.jsx` | Routes per role; public front page and sign-in when logged out |
| `components/Shell.jsx` | Green side menu, OCR status, notification bell |
| `components/bits.jsx` | `ScanSnippet` (crop of the scan with a red-pen ring), `DocImage` (scan with boxes), `Alerts`, pills |
| `components/claimbits.jsx` | `Finding`, `Money` (bill to payable), `Checklist`, `History`, `ScoreWords` |
| `pages/Landing.jsx`, `Login.jsx` | Front page, sign-in with demo buttons |
| `pages/Home.jsx` | Clinician "Today" |
| `pages/Patients.jsx`, `Patient.jsx` | Patient list, record (medicine timeline, results chart) |
| `pages/ReviewQueue.jsx`, `DocumentReview.jsx` | Papers to check, single paper review |
| `pages/Upload.jsx` | Upload with live status |
| `pages/ClaimsList.jsx`, `Claim.jsx` | Claims for clinicians and patients |
| `pages/ReviewerClaim.jsx`, `Rules.jsx` | Insurer queue and decision, policy rules |
| `pages/MyRecord.jsx` | Patient "My claims" and record |
| `pages/Admin.jsx` | Users, OCR engine, audit log |

Development: `cd frontend && npm install && npm run dev` (port 5173, proxies `/api` to 8000).
Release: `npm run build`, then commit `frontend/dist`.

Design rules ("Scrub"): scrub green `#0D4A3A` for structure, pen blue `#2341D6` for anything read off
paper, red pen `#D3261C` for problems, one typeface (Schibsted Grotesk) plus Kalam only to imitate
handwriting, sentence-case labels, no decorative icons or gradients. Tokens are at the top of `src/styles.css`.

## 9. Security

- Patient identifiers, OCR text, extracted values and uploaded files are AES-256-GCM encrypted with
  `MEDISCAN_DATA_KEY`. Clinical tables hold only a patient id, so they stay queryable.
- Passwords are bcrypt; sessions are JWTs signed with `MEDISCAN_SECRET_KEY`.
- Every sign-in, view, upload, edit and decision is written to `AuditLog`.
- Uploads are de-duplicated by SHA-256.
