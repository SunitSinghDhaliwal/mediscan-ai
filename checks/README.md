# Check set: one document of every kind

Use this folder to confirm that the engine still recognises and reads every kind of paper. It has one clean page of
each of the 22 document kinds in the OCR benchmark, plus three extra claim-form files. Each page comes with its
answer key.

```bash
.venv/bin/python checks/run_checks.py                                  # Unlimited-OCR if its server answers, else Tesseract
.venv/bin/python checks/run_checks.py --engine tesseract
.venv/bin/python checks/run_checks.py --engine unlimited --url http://GPU-HOST:8001
.venv/bin/python checks/run_checks.py --only claim_form                # just the files whose name contains this
.venv/bin/python checks/make_checks.py                                 # rebuild images/ and truth/ (same pages every time)
.venv/bin/python checks/run_checks.py --engine unlimited --save-ocr ocr_cache/unlimited   # GPU machine: keep its readings
.venv/bin/python checks/run_checks.py --engine tesseract --cache ocr_cache/unlimited      # replay them on any laptop
```

The GPU machine's to-do list is in `docs/GPU_MACHINE_TASKS.md`.

`run_checks.py` prints one line per document and writes `checks/results_<engine>.md`. For each document it reports:

- **Status:**
  - `OK`: the right document type, with fields read.
  - `OK (not parsed)`: a kind the app doesn't read yet (consent form, OPD notes, ...). It is correctly left as
    `unknown`.
  - `EMPTY`: a kind the app should read came back with no fields.
  - `WRONG TYPE`: the engine took it for another kind of document.
- **Fields:** how many fields came back with a value.
- **Key values found:** how many values from the answer key (names, dates, IDs, amounts, drug names, ...) appear in
  what the engine extracted. It checks extracted fields and tables, not the raw OCR text. Two things make it
  undercount:
  - names written surname-first in boxes are printed in a different order from the stored record;
  - with Tesseract, handwritten digits are often misread (8 as 3, 1 as `}`).

You can also upload any file from `images/` through the app (Upload page) and look at it on the review screen.

## What's in `images/`

| Files | What it is |
|---|---|
| `claim_form_part_a`, `claim_form_part_b` | The official IRDAI health claim form: Part A (insured) and Part B (hospital), one capital per box |
| `claim_form_both_parts.pdf` | Both parts of the same claim as one two-page PDF |
| `claim_form_part_a_real_blank_filled.png` | The real printed Part A blank, filled in by hand. It's a poor scan: Tesseract can't read even its headings, so it needs Unlimited-OCR. No answer key. |
| `medical_certificate` | Indian Medical Council Regulations 2002, Appendix 2 (leave / fitness certificate) |
| `vaccination_card` | Mother and Child Protection card (2018), identification page |
| `encounter_adult`, `encounter_child`, `intake`, `prescription`, `rx_handwritten`, `lab_report`, `lab_report_alt`, `discharge_summary`, `policy_schedule`, `hospital_bill`, `payment_receipt` | The other kinds the app reads |
| `opd_notes`, `radiology_report`, `pharmacy_invoice`, `referral_letter`, `consent_form`, `vitals_chart`, `thermal_receipt`, `insurance_ecard` | Kinds the app doesn't read yet; they should come back `unknown` |

The pages are made by the benchmark generator (`mediscan/synth/ocrbench.py`, `official.py`) as clean digital
exports, so a failure points at the reader, not at the photo quality. For photos, scans and faxes of the same
kinds, use the 4,000-image set in `data/ocr_bench` (see `docs/OCR_BENCHMARK.md`). The vaccination card's
immunisation pages (year 1 and year 2) are covered by `tests/test_official_parsers.py`.
