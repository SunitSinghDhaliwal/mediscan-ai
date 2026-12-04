# MediScan AI: insurance checks and testing

How a claim is checked, scored and decided, where the rules come from, and how every accuracy number
was measured. See [HANDOVER.md](HANDOVER.md) for status and [ARCHITECTURE.md](ARCHITECTURE.md) for the code layout.

## Part 1: the claim checker

Code: `mediscan/insurance/checker.py` (`check_claim`) and `mediscan/insurance/rules.py` (the rule tables).
The backend calls it from `backend/app/services/claims.py` whenever a claim is sent, a paper finishes
being read, or a reviewer asks to re-check.

### Input and output

Input: the extracted papers of one claim (doc type, fields, tables, each with page boxes), the bill numbers
and file hashes of every other claim (for duplicates), and the amount already paid this policy year.

Output:

- `checks`: one entry per check, `{id, category, status: pass|warn|fail, title, detail, evidence[], hard}`.
  Evidence points at a document, a field and its box on the scan, which the UI shows as a circled snippet.
- `admissible`: the payable amount as a list of lines (bill, then each deduction) plus the total.
- `score` (0 to 100), its four `parts`, and `state` with a plain-language `state_reason`.
- `summary`: patient, insurer, policy number, diagnosis, ICD-10, dates, hospital, missing papers.

### The checks

| Category | Check id | What it looks at |
|---|---|---|
| Documents | `doc_<type>`, `docs_complete` | Claim form, policy schedule, discharge summary, itemised bill, payment receipt are present (cashless claims don't need the receipt). Lab reports and prescriptions are supporting papers. |
| Consistency | `name_match` | Same patient name on every paper (fuzzy, so OCR slips don't trip it) |
| | `dates_match`, `window` | Admission and discharge dates agree between bill, discharge summary and claim form; supporting papers fall inside the stay (with a margin) |
| | `diagnosis_match` | The claimed diagnosis matches the discharge summary |
| | `bill_maths` | Line items add up to the bill total; a row whose qty × rate differs is repaired if that makes the total agree |
| | `claimed_vs_billed` | The claimed amount isn't more than the bill |
| | `receipt_amount`, `receipt_bill_no` | Receipt plus advance settles the bill; receipt refers to this bill |
| | `drugs_supported` | Every billed medicine appears on a prescription or the discharge summary |
| Policy | `policy_active` | The policy period covers the admission date (hard: blocks approval) |
| | `initial_waiting` | No illness claims in the first 30 days of a new policy (accidents excepted) |
| | `ped_waiting` | Pre-existing diseases declared on the schedule: 36 months |
| | `specific_waiting` | Condition-specific waits by ICD-10 prefix (cataract H25 24 months, hernia K40 24, knee replacement M17 36, kidney stones N20 24, gall stones K80 24) |
| | `exclusion` | Permanently excluded: cosmetic (Z41), alcohol-related (F10), sterilisation (Z30), maternity (O) |
| | `room_rent` | Room rate against the plan's cap (1% of sum insured a day, or a room category) |
| | `non_payable` | Bill lines on IRDAI's list of non-medical items (gloves, masks, admission kit, documentation charges, ...) |
| | `duplicate_bill`, `duplicate_file` | The bill number or the exact scan was already used on another claim (hard) |
| | `policy_no` | Policy number on the claim form matches the schedule |
| Extraction | `extraction`, `bill_rows_unread`, `bill_rows_misread` | Key fields read with enough confidence; numbered bill rows that couldn't be read (the total check is skipped and a person is asked to look) |

### Payable amount

Bill total, then in order:

1. Non-payable items are removed.
2. If the room is above the cap, the excess room rent comes off, and charges tied to the room (nursing,
   doctor visits, OT; not medicines or implants) are paid in the same proportion as cap / room rate.
3. Medicines not supported by any prescription come off.
4. The amount is limited to what was claimed.
5. Co-pay comes off, if the plan has one.
6. The amount is limited to the sum insured left this year.
7. A blocking reason (lapsed policy, waiting period, exclusion, duplicate) makes the payable amount 0.

### Score and state

Score = documents (30) + consistency (30) + extraction (20) + policy (20). Within consistency, a failed
check costs twice its weight and a warning half of it.

- **incomplete**: a required paper is missing. The claim goes back to the patient with the list.
- **manual_review**: any hard failure, any failed check, or a score below 80. Shown as "flagged"; the
  reviewer must write a reason for any decision.
- **ready**: everything passed or only minor warnings.

In the app, `manual_review` and `ready` both become **With the insurer** (`under_review`). The reviewer
then approves (amount editable), asks the hospital for a paper (`docs_requested`), or rejects. Every
step is a `ClaimEvent`, the patient gets a notification, and the decision is audit-logged.

### Where the rules come from

- **Claim papers**: the standard claim form (Part A by the insured, Part B by the hospital), set out in
  IRDA's TPA circular of 28 March 2016 (Annexure 30), and the document checklists insurers publish.
- **Waiting periods**: IRDAI Master Circular on Health Insurance Products, 29 May 2024
  (IRDAI/HLT/CIR/PRO/84/5/2024). PED and specific waiting periods are capped at 36 months; moratorium 60 months.
- **Non-payable items**: IRDAI's lists of non-medical items in the standardisation guidelines.
- **Room-rent caps, proportional deduction, co-pay, the five demo plans**: typical retail policy wording.
  They are examples, not regulation, and live in `rules.py` (`PLANS`, `ROOM_CATEGORIES`).

The reviewer can see all of this on the **Policy rules** page (`GET /api/system/rules`).

## Part 2: testing

### Why synthetic data

The original dataset's labels were broken, so accuracy couldn't be measured against them. `mediscan/synth`
generates papers with complete ground truth: every value, every tick box, its box on the page, and for
claims the planted problems.

```bash
python -m mediscan.synth.generate --out data/synthetic --forms 200 --patients 20 --claims 30
```

- `encounter.py`: the two encounter-form templates, filled in one of five handwriting fonts, with scanner
  effects (rotation, blur, noise, uneven light).
- `clinical.py`: per-patient intake forms, prescriptions, lab series and discharge summaries built around a
  scenario (e.g. penicillin allergy plus Augmentin, potassium rising on telmisartan + spironolactone).
- `insurance.py`: full claims with problems planted on purpose: missing paper, name mismatch, dates outside
  the stay, bill total mismatch, claim above bill, room over cap, waiting period, lapsed policy, diagnosis
  mismatch, duplicate bill, unsupported drug.

`demo/data` is a fixed set from this generator: 40 forms, 6 clinical patients, 12 claims. These are the same
images that were sent to Kaggle. It was made by an earlier version of the generator, which sometimes started
the policy less than 36 months before an admission for a declared pre-existing disease. Claims C106 and C108
have that (heart failure and coronary disease, policies 26 and 30 months old), so their truth files list
`ped_waiting` as a problem too; today's generator never produces it by accident.

### The tests

| Command | What it measures |
|---|---|
| `python -m pytest tests` | 90 tests of the engine (plus the OCR benchmark's own tests): intake forms (tick boxes found and read on the 6 demo intake forms and a US-layout form in `tests/fixtures/`, US and Indian date order, text fields), multi-page PDFs, OCR engine choice, GPU timeout and fallback, saved GPU results, Unlimited-OCR output parsing, contrast correction of faded scans, clinical alerts (allergy, curated and DDInter interactions, vitals, labs, trends, diagnostic patterns), the optional BioClinicalBERT check (stand-in scorer; the real model on 36 clean/garbled terms and with the network blocked, skipped when not installed), the claim checker on all 12 demo claims (every planted problem caught, clean claims pass), and real Tesseract reads of demo papers (skipped when Tesseract isn't installed) |
| `cd backend && python -m pytest` | 21 API tests (login, roles, encryption, upload, de-duplication, SHA-256 checked at upload and on read, store-wide integrity check, claim uploads can't link another patient's file, stage timings, live status, audit, sign-off rules, claim permissions, multi-page page image, intake tick boxes into the record) using the `files` OCR backend |
| `python eval/eval_forms.py --data demo/data/forms [--engine unlimited]` | Encounter forms: exact-match per field, character error rate, tick-box accuracy, how many errors slipped past review |
| `python eval/eval_docs.py` | Typed documents: type detection and key fields |
| `python eval/eval_claims.py --data <claims> --engine tesseract` | Whole pipeline on claims: planted problems caught, false alarms |
| `python eval/eval_claims.py --data <claims> --engine truth` | The rules alone, fed perfect readings |
| `python eval/eval_latency.py [--engine unlimited --url ...]` | Time per paper and per stage (preprocess, OCR, parse, optional BERT), by document type |

Results are written to `eval/results/`.

### Results so far (Tesseract on CPU)

| Test | Result |
|---|---|
| Encounter-form fields read exactly (40 forms) | 59.0%, character error rate 58.4% |
| Tick boxes | 97.8% (adult form), 100% (child form) |
| Intake-form tick boxes (no template) | 66 of 66 answers on the 6 demo intake forms, 13 of 13 on the US-layout test form |
| Fields sent to a person (confidence < 0.80) | 1,067 of 2,240; 11.5% of auto-accepted fields were still wrong |
| Typed documents, type detected (77 papers) | 100% |
| Typed documents, key fields correct | 93.1% |
| Claims, problems caught, rules alone | 29 of 29, no false alarms, all 10 clean claims pass |
| Demo claims (12), rules alone | 10 of 10, no false alarms, all 5 clean claims pass (checked by `pytest tests`) |
| Claims, problems caught, full pipeline with Tesseract | 26 of 29 (2 bill totals sent to a person as unread rows, 1 unprescribed drug missed) |
| Speed (`eval/eval_latency.py`, 157 demo papers) | median 1.8 s per paper, p90 6.6 s; adult encounter forms 7.2 s, child 3.2 s, prescriptions 1.1 s (laptop CPU) |
| Faded scan, lab result rows read | 10 of 10 with contrast correction, 0 without (`tests/test_preprocess.py`) |

### Unlimited-OCR

On a Kaggle T4 (fp16, with the `masked_scatter_` patch) 7 of 10 demo papers came back as clean,
layout-tagged text in 28 to 94 seconds each. The other 3 hit repetition loops. **The GPU column of the README
table has not been measured yet**: the A6000 with Unlimited-OCR is a separate machine. On that machine, with
the repo and `requirements.txt` installed:

```bash
python ocr_server/server.py                                   # terminal 1: the OCR server (see HANDOVER.md)

# terminal 2: the same data the Tesseract numbers came from (fixed seed, so identical papers)
python -m mediscan.synth.generate --out data/synthetic --forms 0 --patients 20 --claims 30
python -m mediscan.synth.generate --out data/eval_claims --forms 0 --patients 0 --claims 30
python eval/eval_forms.py --data demo/data/forms --engine unlimited        # -> eval/results/forms_unlimited.*
python eval/eval_docs.py --engine unlimited                               # -> eval/results/docs_unlimited.json
python eval/eval_claims.py --data data/eval_claims/claims --engine unlimited
```

Then copy the numbers into the GPU column of the table in README.md and commit `eval/results/`.

To keep the GPU readings for laptop demos (the app reuses them by file hash, see ARCHITECTURE.md):

```bash
python scripts/ocr_batch.py                                   # demo/data -> ocr_out/unlimited/<path>.json
python scripts/import_kaggle_ocr.py ocr_out/unlimited --images demo/data   # -> ocr_cache/unlimited/
```

`ocr_cache/unlimited_by_path/forms` (written by the import) also works with
`eval/eval_forms.py --ocr-dir`, which scores saved readings without the server running.

### Checking the app by hand

`run_demo.sh --reset`, then follow the five-minute demo in HANDOVER.md. Things worth checking:

- an upload goes queued → reading → "To check" live, without a refresh;
- correcting a field changes "Saved as" and the progress bar;
- signing off a paper adds its medicines, results and alerts to the record;
- a patient sending a claim with a missing paper gets "Papers missing" with the list;
- a reviewer can't decide a flagged claim without a written reason;
- the patient's bell shows the decision.
