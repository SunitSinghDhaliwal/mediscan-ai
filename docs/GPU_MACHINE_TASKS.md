# Tasks for the GPU machine (Unlimited-OCR)

When asked to "carry out the tasks", do steps 1 to 6 below in order. This is the machine with the Unlimited-OCR
model. On the laptops the app has only been tested with Tesseract.

**The goal:** for the demo, every document type the app supports must be recognised and read completely with
Unlimited-OCR. That includes:
- the official forms: the IRDAI claim form Part A and Part B, the medical certificate (Medical Council
  Appendix 2) and the Mother and Child Protection vaccination card;
- the encounter forms, intake form, prescriptions, lab reports, discharge summaries, bills, receipts and policy
  schedules.

The demo is the next day, so fix what's broken, prove it with the checks, and hand back working code. The OCR
benchmark for the report's Tables 12/21 is *not* part of this. Don't run the 4,000-image benchmark.

## Ground rules

- **No external APIs.** Patient data must never leave the machine: no cloud OCR, no hosted LLM.
- **Fix the readers, never the answer keys** (`checks/truth/`, `data/ocr_bench/truth/`, `demo/data/**/truth`).
  If a result disagrees with them, the reader is wrong.
- **Don't break the Tesseract fallback.** Laptops without a GPU depend on it. After every change, run:
  - `python -m pytest tests` and `cd backend && python -m pytest` (all must pass);
  - `python checks/run_checks.py --engine tesseract` (no new `EMPTY` or `WRONG TYPE`).
- **Follow the printed form, not the generator.** All papers are synthetic. A fix keyed to the form's printed
  labels and headings is right; one that only fits our generator's exact pixel layout is not.
  `checks/images/claim_form_part_a_real_blank_filled.png` is the only real printed blank, filled by hand: the
  hardest test.
- **Git:** work on a branch named `gpu-fixes`, commit as you go, push, and open a pull request into `main` with
  `gh pr create`. Never commit `.env`, `data/` or `ocr_out/` (`.gitignore` covers them).

## 1. Setup

```bash
git pull                                       # the repo is already cloned on this machine
git checkout -b gpu-fixes origin/main           # or from the branch named in the pull request, if not merged yet
python3 -m venv .venv && . .venv/bin/activate   # if .venv doesn't exist
pip install -r requirements.txt pytest
[ -f .env ] || python scripts/init_env.py
```

Start the OCR server in the Python environment where Unlimited-OCR already runs (see `docs/HANDOVER.md`,
"GPU machine"), and leave it running:

```bash
pip install -r ocr_server/requirements.txt
UNLIMITED_OCR_MODEL=/path/to/weights python ocr_server/server.py     # http://127.0.0.1:8001
curl -s http://127.0.0.1:8001/health                                 # must answer
```

The 4,000-image set is already on this machine in `data/ocr_bench/`. Step 4 uses a small part of it. If it's
somewhere else, pass `--data <folder>`.

## 2. Check every document type (about 10 minutes)

```bash
python checks/run_checks.py --engine unlimited --save-ocr ocr_cache/unlimited
```

`checks/images/` holds 28 clean documents, one of every kind plus the variants of the official forms, each with
its answer key in `checks/truth/` (see `checks/README.md`). The command:
- prints a line per document;
- writes `checks/results_unlimited.md`;
- saves Unlimited-OCR's reading of every page to `ocr_cache/unlimited/<sha256>.json`.

Commit those readings. With them, the laptops can replay exactly what the GPU read (`--cache ocr_cache/unlimited`),
and the demo shows GPU-quality results for these files.

**Done means:** every document has the right type, and at least these fields are present with the values in its
answer key:

| Document | Must read |
|---|---|
| `claim_form_part_a` (IRDAI Part A) | `policy_no`, `tpa_id`, `insured_name`, `address`, `city`, `state`, `pin`, `phone`, `email`, `patient_name`, `dob`, `hospital`, `admission_date`, `discharge_date`, `claimed_amount`, `pan`, `account_no`, `bank`, `ifsc` |
| `claim_form_part_b` (IRDAI Part B) | `hospital`, `hospital_id`, `doctor`, `doctor_reg`, `patient_name`, `ip_no`, `dob`, `admission_date`, `discharge_date`, `diagnosis`, `icd10`, `claimed_amount` |
| `claim_form_both_parts.pdf` | Part A and Part B fields together (two pages read as one document) |
| `claim_form_part_a_real_blank_filled` | As many Part A fields as possible. Tesseract gets 0. There's no answer key, so compare with the image by eye. |
| `medical_certificate` (fitness) | `clinic`, `doctor`, `registration_no`, `certificate_no`, `date`, `patient_name`, `address`, `identification_marks`, `fit_to_join`, `place`, `council` |
| `medical_certificate_leave` | as above, plus `illness`, `absence`, `leave_from` |
| `vaccination_card` (identification page) | `mother_name`, `father_name`, `address`, `mother_mobile`, `father_mobile`, `rch_id`, `bank`, `account_no`, `ifsc`, `lmp`, `edd`, `child_name`, `dob`, `birth_weight`, `birth_registration_no`, `child_rch_id`, `asha`, `anm` |
| `vaccination_card_year1`, `vaccination_card_year2` | `tables["vaccinations"]` holds every vaccine in `truth/<name>.json` → `document.given`, each with its date |
| `encounter_adult`, `encounter_child`, `intake`, `prescription`, `rx_handwritten`, `lab_report`, `lab_report_alt`, `discharge_summary`, `hospital_bill`, `payment_receipt`, `policy_schedule` | Every value in the answer key's `document` (patient details, medicines, lab rows, bill rows, totals, tick boxes) |
| `opd_notes`, `radiology_report`, `pharmacy_invoice`, `referral_letter`, `consent_form`, `vitals_chart`, `thermal_receipt`, `insurance_ecard` | Type `unknown`: the app has no reader for these and must not mislabel them |

Compare the fields themselves, not only the "key values found" column, which undercounts:
- names in character boxes are printed surname-first;
- dates are stored as DD/MM/YYYY.

## 3. Fix the readers

Unlimited-OCR's output differs from Tesseract's:
- it returns text blocks tagged with boxes (`<|det|>...<|/det|>`), Markdown and HTML tables;
- `mediscan/ocr/unlimited.py` turns that into lines and words with positions, which every reader works on;
- values written one capital per box may come back spaced ("B A N S A L") or joined to the next label.

| What | Code |
|---|---|
| Document type for every paper | `SIGNATURES`, `classify()` in `mediscan/extract/engine.py` |
| IRDAI claim form | `parse_claim_form`, `IRDAI_SECTIONS`, `_parse_irdai`, `_tidy`, `_uncomb`, `_box_date` in `mediscan/extract/documents.py` |
| Claim form tick boxes (gender, relationship, room, document check list, ...) | `mediscan/extract/claim_ticks.py`, read from pixels. Labels are placed with a Tesseract reading of the page even when Unlimited-OCR read it, so **keep Tesseract installed on the GPU machine**: without it the tick boxes are left for the reviewer. |
| Medical certificate | `parse_certificate` (regexes over the page's prose), same file |
| Vaccination card | `parse_vaccination_card`, `_inline_values`, `_vaccinations` (grid read by word position), same file |
| Other typed documents | `parse_prescription`, `parse_lab`, `parse_discharge`, `parse_bill`, `parse_receipt`, `parse_policy`, `parse_intake`, same file |
| Encounter forms | `mediscan/extract/forms.py`, `register.py`, `form_layouts.json` |
| Tick boxes on intake forms | `mediscan/extract/tickboxes.py` |
| Value checks and repairs (dates, phone, ICD-10, ...) | `mediscan/extract/validate.py` |

For each document that isn't fully read:
1. See what the engine got:
   ```python
   from mediscan.extract.engine import Engine
   r = Engine(ocr="unlimited").process(open(path, "rb").read(), name)
   print(r.to_json()["ocr_text"])
   for k, f in r.fields.items():
       print(k, f["value"], f["conf"])
   ```
2. Fix the reader.
3. Add a test that replays the saved GPU reading, so it runs on laptops without a GPU:
   `Engine(ocr="tesseract", cache_dir=Path("ocr_cache/unlimited")).process(...)` takes the page from the saved
   reading. See `tests/test_engine.py::test_gpu_readings_can_be_saved_and_replayed`. Put the tests in
   `tests/test_official_parsers.py`, or next to the reader they cover.
4. Re-run step 2 and the ground-rule checks.

Repeat until step 2 shows every document done.

## 4. The official forms as people will upload them (about 30 minutes)

Clean pages aren't enough: in the demo, forms may be photographed or scanned. Run the official kinds from the
198-image smoke subset (every capture type: phone photo, flatbed, photocopy, fax, WhatsApp copy, damaged,
rotated):

```bash
python eval/app_smoke.py --subset smoke --engine unlimited --kinds claim_form medical_certificate vaccination_card
python eval/app_smoke.py --subset smoke --engine unlimited --kinds encounter_adult intake prescription lab_report discharge_summary hospital_bill
```

Look at the pages that got the wrong type or few fields and fix what can be fixed in the readers. Rotated pages
are a known weak spot: the app has no step that turns a page upright, and Tesseract's `osd` data could provide
one. If you add it, also test that upright pages aren't turned.

## 5. Make the demo work

```bash
MEDISCAN_OCR_BACKEND=auto ./run_demo.sh --reset     # reloads the demo data through the GPU (10-15 minutes)
```

Open http://127.0.0.1:8000 and go through the demo in `README.md` ("A five-minute demo script"). The accounts are
doctor@, reviewer@, patient@ and admin@mediscan.local, all with password `mediscan123`. Then upload through the
Upload page:
- `checks/images/claim_form_both_parts.pdf`;
- `checks/images/medical_certificate.jpg`;
- `checks/images/vaccination_card.jpg`.

Each must open on the review screen with its fields boxed on the scan. Fix anything that errors or shows empty.

Then save the GPU's readings of the demo papers, so a laptop running the demo without the GPU shows the same
results:

```bash
python scripts/ocr_batch.py --src demo/data --out ocr_out/unlimited --url http://127.0.0.1:8001
python scripts/import_kaggle_ocr.py ocr_out/unlimited --images demo/data      # -> ocr_cache/unlimited/
```

Commit `ocr_cache/unlimited/`.

## 6. Hand back

Push `gpu-fixes` and open a pull request into `main` (`gh pr create`). The description should give:
- each document type with what it reads now, and what still fails (if anything);
- the fixes made;
- the step 4 smoke results for the official kinds;
- whether the demo run in step 5 worked end to end;
- the GPU model and the OCR server settings used (`OCR_MODE`, `OCR_MAX_SECONDS`).
