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

`load` decodes JPG/PNG/TIFF and every page of a PDF (PyMuPDF, 200 dpi), capping the long side at 2400 px.
`deskew` finds the dominant line angle with a Hough transform and rotates the page straight.
`correct_contrast` fixes faded, grey or under-exposed scans: when the gap between ink (darkest 0.3% of the
page) and paper (median) is under 100 grey levels, it stretches that range back to black-on-white and evens
out local contrast (CLAHE on lightness). Clean scans (the demo papers measure 139-240) are left untouched, so
they read exactly as before. On a demo lab report faded to grey (ink 110, paper 210), Tesseract read none of
the 10 result rows without the correction and all of them with it (`tests/test_preprocess.py`).
`load_pages` runs `preprocess` (deskew, then contrast correction) on up to `MAX_PAGES` (10) pages; `stack` puts the pages of a multi-page PDF one under
another (24 px apart) so the rest of the pipeline sees one tall page with one coordinate system.
`remove_rules` (strip printed table lines before Tesseract, and the short walls between character boxes: a
vertical stroke that runs from one printed line to the next is a wall, a letter inside a box isn't, so "B|A|N|S|A|L"
reads as "BANSAL"), `snap_square` and
`ink_fraction` (used for tick boxes) live here too. `GET /api/documents/{id}/page` serves the same
image (`document_image`: every page, straightened and stacked), so boxes drawn in the UI line up with the scan.

**Multi-page PDFs.** Each page is OCR'd on its own (one GPU call per page), then `ocr.base.merge` joins the
pages, shifting each page's boxes down by its offset in the stacked image. Classification and the document
parsers run on the merged page, so a discharge summary or bill that continues on page 2 is read in full.
Encounter forms are one page: the template is registered on page 1. A PDF longer than 10 pages is cut, and
the review screen says "Only the first 10 of N pages were read".

## 2. OCR (`mediscan/ocr/`)

- `base.py`: shared types. `Word(text, box, conf)`, `Line(words, block)`, `OcrPage(width, height, lines, engine, ms, raw)`.
- `base.py` also has `merge`, which joins the OCR of several pages (see section 1).
- `unlimited.py`: client for `ocr_server/server.py`. Unlimited-OCR answers with blocks like
  `<|det|>table [x1, y1, x2, y2]<|/det|>...` on a 0 to 999 grid. `parse()` turns that into lines with
  pixel boxes; HTML tables and tab-separated tables become one line per row.
- `tesseract.py`: `pytesseract.image_to_data`, grouped into lines, neighbouring fragments on the same row merged.

**Choosing the engine (`Engine.page_ocr`)**, with `MEDISCAN_OCR_BACKEND`:

| Setting | Behaviour |
|---|---|
| `auto` (default) | Unlimited-OCR if `GET /health` answers, otherwise Tesseract. If the GPU call errors or times out (`MEDISCAN_OCR_TIMEOUT_S`, default 300 s per page), or the output looks garbled (fewer than 5 words, or under 20% distinct words), the page is re-read with Tesseract. The document records which engine read it, e.g. `tesseract (GPU OCR failed)`; a multi-page document read by both shows `unlimited + tesseract (...)`. |
| `unlimited` | GPU only; errors are not hidden. |
| `tesseract` | CPU only. |
| `files` | Reads prepared OCR text from `<MEDISCAN_OCR_SAMPLES_DIR>/<name>.md`. Used by the API tests. |

**Time limits on the GPU.** `ocr_server/server.py` wraps the model's `generate()` so every page stops after
`OCR_MAX_LENGTH` new tokens (default 8192) or `OCR_MAX_SECONDS` (default 180), whichever comes first. Without
this, a page caught in a repetition loop could keep generating (some versions of the model's `infer()` allow
32,768 tokens) and hold the GPU long after the app had timed out and moved on. Keep the app's
`MEDISCAN_OCR_TIMEOUT_S` above `OCR_MAX_SECONDS`.

**Saved GPU results.** Before OCR, the engine looks for `ocr_cache/unlimited/<sha256>.json` (page 1) and
`<sha256>_p<n>.json` (page n of a PDF). If the same scan was read by Unlimited-OCR earlier, that reading is
reused, so a laptop can show GPU-quality results. `scripts/ocr_batch.py` (against the GPU server) or
`kaggle/run_unlimited_ocr.py` produce the readings; `scripts/import_kaggle_ocr.py` files them into the cache.

## 3. Classification (`Engine.classify`)

Printed headings and key phrases are fuzzy-matched (rapidfuzz) against a signature list per paper type:
`patient_encounter_form`, `encounter_form_child`, `intake`, `prescription`, `lab_report`,
`discharge_summary`, `hospital_bill`, `payment_receipt`, `claim_form`, `policy_schedule`, `medical_certificate`,
`vaccination_card`. The score is kept as `classification_conf`. When no phrase is found exactly, a fuzzy match
on the first lines is accepted only if every word of the phrase is on the line, so a certificate's "To be filled
in by the applicant" isn't taken for the claim form's "to be filled in by the insured".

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

## 4b. Tick boxes on other forms (`mediscan/extract/tickboxes.py`)

Intake forms (and any form without a measured layout) have tick boxes in unknown places, so they are found
on the page itself:

1. **Find the squares** (`find_boxes`). Only horizontal and vertical strokes are kept (a morphological
   opening), so the diagonal strokes of a tick or cross drop out. A box is an outer outline 1-2% of the page width whose
   four sides are continuous, whose corners are inked (round letters fail), with white space just outside it.
   A tick that overshoots its box spoils that outline; two fallbacks recover it (the clean square hole inside
   the box, or a box-sized window with four sides, a thin border and ink inside), but only on rows where clean
   boxes were found, so bold headings can't produce boxes. Squares of an odd size are dropped.
2. **Read the page again with the boxes painted out** (`mask_boxes`; intake forms read by Tesseract only), so tick
   marks don't become junk like `XlPhone` or `LlYes` inside the surrounding words, or lower their confidence.
   Other papers are never masked: a stray square on a bill must not erase a character.
3. **Read them** (`read_tickboxes`). Ticked = ink fraction above 0.06, as on the encounter forms. Each box takes
   the words to its right as its option. A row splits into groups where text or a wide gap comes before a box.
   A group's question is the text just left of it, or the line above. Groups are named by what they ask or
   offer (`gender`, `pronouns`, `preferred_contact`, `insurance_relationship`, `treated_before`, `conditions`,
   `has_meds`, `has_allergies`, `has_surgery`, `smoker`, `alcohol`, `drugs`, `access_barriers`); anything else
   becomes `choice_<n>` labelled with its question. `conditions` is check-all-that-apply (a list); the rest
   take one answer, and two ticks in a one-answer group drop its confidence to 0.40.

On sign-off, ticked conditions become diagnoses in the record, and "No" to "Do you have allergies?" counts as a
recorded allergy status (no "Allergy status unknown" alert).

**Date order.** Every date is stored as DD/MM/YYYY. An intake form that prints `MM/DD/YYYY` (US layout) has
its dates read month first (`date_mdy` in `validate.py`); otherwise day first.

## 4c. Typed documents (`mediscan/extract/documents.py`)

- `key_values`: `Label: value` pairs. A colon is required (so "Room" inside a sentence isn't taken as a
  label), with a short list of exceptions such as "Gross Total"; a question label ends at its `?`.
- `sections`: text under headings like "Diagnosis" or "Medications on discharge".
- Row parsers: `med_row` (name, strength, frequency like 1-0-1, duration), `lab_row` (test, value, unit,
  range, H/L flag), `BILL_ROW` (S.No., item, qty, rate, amount). Rows keep their box on the page.
- `PARSERS[doc_type]` builds each paper's fields and tables. The claim form is the IRDAI standard form: Part A
  (insured) and Part B (hospital) are separate pages, each read section by section (`IRDAI_SECTIONS`), since
  labels such as "Name" repeat across sections. Values written one capital per box are rejoined, and
  `D D M M Y Y` dates are rebuilt. The claim checker reads each field from whichever page has it (the
  diagnosis is only on Part B). The older one-page layout still parses. The rotated "SECTION A/B/..." labels down
  the right edge are ignored.
- Medical certificate (Indian Medical Council Regulations 2002, Appendix 2): read from the page's prose
  ("certify hereby that ... whose signature ... suffering from ... absence from duty of ... with effect from ...",
  and the fitness paragraph): patient, illness, leave and start date, fit to join, doctor, registration number,
  council, certificate number, date, address and identification marks.
- Vaccination card (MoHFW/MWCD Mother and Child Protection card, 2018): the identification page by its labels
  (mother, father, mobiles, RCH IDs, bank, LMP/EDD, child, date of birth, ASHA/ANM, ...); the immunisation pages
  by position, each vaccine taking the date written in the cell to its right, into `tables["vaccinations"]`
  (doses listed under "Missed dose tracking" go to `tables["missed_doses"]`). Card dates are dd/mm/yy, or
  mm/dd/yyyy as the printed caption asks.
- `checks/` has one clean page of every kind with its answer key; `python checks/run_checks.py` reports what the
  engine reads from each (see `checks/README.md`).

## 5. Validation and confidence (`mediscan/extract/validate.py`)

Each field has a kind (`date`, `bp`, `phone`, `pulse`, `temp`, `icd10`, `policy`, ...). `check(kind, raw)`
repairs typical misreads (O→0, l→1, S→5 in numbers; 1→I at the start of an ICD-10 code), checks ranges
and formats, and returns `(value, valid)`. `snap(value, vocab)` matches drug, allergen, condition and
provider names to `mediscan/clinical/vocab.py`. Confidence starts from the OCR confidence, is cut by 55%
for an invalid value and capped at 0.85 when a value was snapped to the dictionary. Anything under
**0.80** (`MEDISCAN_REVIEW_THRESHOLD`) is shown as "check this".

**Stage timings.** Every extraction result carries `timings` (milliseconds for `preprocess`, `ocr`, `parse`,
and `bert` when the BioClinicalBERT check is on). For encounter forms, `parse` includes the per-zone Tesseract
reads. `python eval/eval_latency.py [--engine unlimited --url ...]` runs the demo papers and writes a
per-document-type table to `eval/results/latency_<engine>.md`. On this project's laptop with Tesseract:
1.8 s median per paper, p90 6.6 s (adult encounter forms are the slow ones, 7.2 s, from zone-by-zone OCR);
deskew is the largest part of preprocessing (about 1 s on a 2400 px page).

**Sign-off.** `POST /api/documents/{id}/approve` refuses (409, with the field keys) while any value under the
threshold is still unchecked: each one must be accepted, corrected or rejected first. Values read with
confidence at or above the threshold that nobody touched count as accepted. Tick-box groups are excluded
(they are read from pixels and shown separately). The review screen's button says "Check N more to sign off"
until then.

## 5b. Optional BioClinicalBERT check (off by default, runs on this computer)

MediScan uses no external API: patient data never leaves the device. The check below runs locally on the
CPU; it only adds flags that a person must look at and never changes a value. `requirements-ai.txt` lists
what it needs.

**BioClinicalBERT term check** (`mediscan/extract/clinical_bert.py`, `MEDISCAN_CLINICAL_BERT=true`). The model
(`emilyalsentzer/Bio_ClinicalBERT`, about 440 MB) is downloaded once with `python scripts/fetch_models.py`
(public model files only, no patient data); `--out <folder>` saves a copy to carry to a computer without
internet. At run time it is loaded from local files only (`local_files_only`, `HF_HUB_OFFLINE`), and a test
runs it with the network blocked. For drug, allergy and diagnosis fields
it splits the value into terms (dropping doses, forms and frequencies). A term passes when the medical
dictionary knows it, or knows every word in it. Otherwise BioClinicalBERT scores the unknown words in a
short clinical sentence ("The patient is allergic to ___."), masking each word piece in turn: the score is
the log-probability of the least likely piece. Under -6.5 the field is marked "Not a recognised clinical
term: ..." and its confidence drops to 0.70, so a person checks it. The bar comes from a measurement on 18
clean and 18 OCR-garbled terms (clean: -4.9 at worst; garbled: -7.9 at best), kept as a test that runs when
the model is installed. About 65 ms per term on a laptop CPU. On the 85 demo papers read with Tesseract,
206 terms were checked: 114 passed on the dictionary, 92 went to the model and 60 were flagged. The flags were
almost all handwriting garble ("Pericitn", "Parecetemol", "Vrdfver", "Dust miter"); no correctly read term
on a printed paper was flagged; the false alarms were "Sunburn" (twice) and the abbreviation "ADD".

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
| `seed.py` | `python -m app.seed --reset` loads `demo/data`; `--if-empty` loads it only into an empty database (what `run_demo` uses) |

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
only) and their own claims. Papers can be added to or removed from a claim only while it is a draft,
incomplete or waiting on requested papers, and never by a reviewer (a reviewer asks for papers through a
decision); every change is in the claim's history and the audit log.

## 7. Clinical alerts (`mediscan/clinical/alerts.py`)

`run_all` checks allergy class clashes (penicillins, sulfonamides, NSAIDs, ...), drug interactions,
vitals out of range (temperature in °F converted), critical lab values, rising or
falling lab trends over three results, diagnostic patterns, and missing data (no allergy status recorded).

**Diagnostic patterns** (`pattern_alerts`) flag combinations of results that match a recognised picture, using
published thresholds: diabetic range (HbA1c >= 6.5 %, fasting glucose >= 126, 2-h glucose >= 200; ADA) and
prediabetes, anaemia (Hb < 12; WHO), reduced kidney function (creatinine > 1.3; KDIGO), dyslipidaemia
(LDL >= 160, total cholesterol >= 240, triglycerides >= 200; NCEP ATP III), hypo- and hyperthyroidism (TSH
with free T4), liver injury (ALT/AST > 3x upper limit, bilirubin > 2), and sustained hypertension (>= 140/90
on two or more papers; ISH 2020). They use the newest result of each test, say "consistent with" rather than
diagnose, and stay quiet when the record already lists the condition. In the demo they fire for Harjit Arora
(BP 146/85 and 148/89, no hypertension diagnosis) and Sneha Bhatia (creatinine 1.58). Each alert carries
evidence (which medication, allergy or lab row, and which document), which the UI turns into scan snippets.

**Drug interactions** come from two places. A curated list in `alerts.py` (13 pairs, each with a written
explanation) is always used; it covers the cardiovascular pairs DDInter's public download lacks and common
Indian OPD combinations. When DDInter's tables have been downloaded (`python scripts/fetch_datasets.py`, into
`datasets/raw/ddinter/`, gitignored because DDInter's terms don't allow redistribution), `clinical/ddinter.py`
adds its **major** and **moderate** pairs (over 120,000; minor and unknown levels are skipped). Indian
generic names are mapped to DDInter's (paracetamol → acetaminophen, aspirin → acetylsalicylic acid, ...).
Brand names are resolved to generics through the curated drug catalog (`mediscan/synth/catalog.py`).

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
- **Integrity (SHA-256).** The upload page hashes each file in the browser (Web Crypto) and sends the hash
  with it; the server hashes what arrived and rejects the file (422, logged as `upload_rejected`) if the two
  differ. Files are stored under their hash, and every read re-hashes the decrypted file and refuses it (409,
  logged as `integrity_failure`) on a mismatch; AES-GCM's tag also catches any change to the stored bytes.
  `POST /api/system/verify-files` (admin) re-checks the whole store. Uploads are de-duplicated by the same hash,
  and a claim upload can't pull in a document that belongs to a different patient.
- **TLS.** `MEDISCAN_HTTPS=1 ./run_demo.sh` serves HTTPS (TLS 1.3) with a self-signed certificate from
  `scripts/make_cert.py`, or your own via `MEDISCAN_SSL_CERTFILE` / `MEDISCAN_SSL_KEYFILE`; the live-update
  socket switches to `wss://` by itself. Responses carry HSTS when served over HTTPS (directly or behind a
  proxy that sets `X-Forwarded-Proto`). The default demo stays plain HTTP on 127.0.0.1.
