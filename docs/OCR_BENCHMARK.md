# OCR benchmark and app test set

A 4,000-image synthetic set that covers every kind of paper a patient or hospital might upload. Each image is
captured the way it would reach the app, and each comes with a full transcription. It has two uses:

1. **App testing.** Upload any image, or run `eval/app_smoke.py` over all of them, to check that every kind of
   page and every capture condition goes through the pipeline without breaking.
2. **OCR engine comparison.** Score Baidu Unlimited-OCR, PaddleOCR (and Tesseract as a baseline) on exactly the
   same images with `eval/ocr_bench.py`.

All people, IDs and organisations are fictional. Every page except the two encounter-form templates carries a
"SYNTHETIC SAMPLE" line. The encounter forms copy the original dataset's layout, and the app's form
registration depends on that layout.

## Build it

```bash
python -m mediscan.synth.ocrbench --out data/ocr_bench --n 4000 --workers 8     # ~15 min on 8 cores, ~0.9 GB
python -m mediscan.synth.ocrbench --out data/ocr_bench_smoke --only-smoke        # just the 198-image subset
```

Each image depends only on `(seed, index)`. The same command gives the same pages on any machine with any number
of workers. To be byte-identical across operating systems (FreeType versions differ), copy the folder instead of
rebuilding it. `data/` is git-ignored.

```
data/ocr_bench/
  images/<id>.jpg|png    e.g. 0046_rx_handwritten.jpg
  truth/<id>.json        transcription and metadata (below)
  manifest.csv / .jsonl  one row per image: kind, capture, handwriting font, bilingual, smoke, size, ...
  README.md              counts for this build
```

## What's in it

**22 document kinds.** 14 of them have a parser in the app. For the other 8, the app must keep the page and
label it `unknown`, not mislabel it.

| Kind | Images | App parses it | Notes |
|---|---|---|---|
| encounter_adult, encounter_child | 220, 140 | yes | the two fixed-layout forms, 5 handwriting fonts, tick boxes |
| intake | 200 | yes | table form with tick boxes |
| prescription | 220 | yes | typed OPD prescription |
| rx_handwritten | 300 | yes (as prescription) | doctor's pad (A5/A4), all clinical content handwritten in shorthand (`1-0-1`, `x 5d`, `B/F`, `c/o`) |
| lab_report | 230 | yes | the original layout |
| lab_report_alt | 260 | yes (as lab report) | other labs' layouts: method column, borderless tables, single panels, A5 |
| discharge_summary | 180 | yes | |
| claim_form | 130 | yes | IRDAI standard claim form (official layout): a page is Part A (insured, sections A–G) or Part B (hospital, sections A–F), values written one capital per box |
| policy_schedule, hospital_bill, payment_receipt | 100, 160, 100 | yes | from the insurance claim generator |
| opd_notes | 200 | no | case sheet or progress notes, handwritten, ruled |
| radiology_report | 200 | no | X-ray, ultrasound, CT, MRI |
| pharmacy_invoice | 220 | no | GST invoice: batch, expiry, MRP, discount, CGST/SGST, amount in words |
| medical_certificate | 140 | yes | official format (Indian Medical Council Regulations 2002, Appendix 2) on a doctor's letterhead: leave, leave and fitness, or fitness; patient signature or thumb impression, identification marks, registration number and council |
| referral_letter | 120 | no | typed letter |
| consent_form | 120 | no | dense small print, handwritten fill-ins, tick boxes |
| vaccination_card | 120 | yes | the government Mother and Child Protection (MCP) card, 2018: the identification page or the child immunisation page (first or second year), dates written between printed slashes |
| vitals_chart | 140 | no | TPR or blood-sugar charts: handwritten numbers in a dense grid, often landscape |
| thermal_receipt | 180 | no | narrow till slips (58/80 mm) in mono font, faint print |
| insurance_ecard | 120 | no | card-sized TPA health card, white text on a coloured band |

The three official formats are built in `mediscan/synth/official.py`, with the wording, field order, options
and check lists of the printed originals:

- Claim form: the IRDAI standard claim form as printed by an insurer
  ([New India Assurance print, Part A and Part B](https://newindia.co.in/assets/docs/know-more/health/Claim_Form.pdf)).
- Medical certificate: Appendix 2 of the 2002 Regulations, which regulation 1.3.3 requires
  ([IJME reprint](https://ijme.in/articles/the-indian-medical-council-professional-conduct-etiquette-and-ethics-regulations-2002/)).
  The patient's address line is added, because regulation 1.3.3 requires it.
- MCP card: the [MoHFW / MWCD 2018 card](https://nhm.gov.in/New_Updates_2018/NHM_Components/Immunization/Guildelines_for_immunization/MCP_Card_English_version.pdf).

Logos and emblems are not copied. Boxed values are transcribed once per word (`SHARMA`, not `S H A R M A`). The
rotated "SECTION A" labels on the claim form are listed in `ignore_text`, so scoring leaves them out.

**9 capture conditions.** Each kind gets each condition in the same proportion.

| Capture | Share | What it does |
|---|---|---|
| digital | 10% | clean export, half PNG, half high-quality JPEG |
| flatbed | 22% | 150 / 200 / 300 dpi, up to about 2° skew, paper tint, noise, slight blur |
| phone | 24% | perspective and keystone, rotation up to 7°, table or cloth background, uneven light, hand shadow, colour cast, blur, 1600–2400 px |
| scan_app | 10% | phone scanner app: flattened lighting, contrast boost or black-and-white, sharpening |
| photocopy | 8% | greyscale JPEG, darkened mid-tones, toner specks, dark edge band, drum streaks |
| fax | 4% | about 100 dpi, thresholded to black and white (1-bit PNG), dropped scan lines, fax header line |
| low_quality | 10% | WhatsApp forward: 800–1280 px, blur or motion blur, JPEG quality 35–55, compressed twice |
| damaged | 7% | folds, coffee stains, faded ink, crumpling, punch holes |
| rotated | 5% | page turned 90, 180 or 270 degrees |

**Also varied:**

- Handwriting in 5 fonts, with per-word size and baseline jitter, in blue, black or blue-black ink.
- Printed text in 4 type families (DejaVu Sans/Serif, Liberation Sans/Serif), with coloured letterheads, some
  in white on a colour band.
- About 15% of the new kinds have a Hindi line in the letterhead and bilingual labels (Devanagari, Lohit font).
- Things people add to paper:
  - signatures
  - tilted rubber stamps (PAID, VERIFIED, ...)
  - handwritten margin notes ("Seen", "Rpt KFT after 1 month")
  - highlighter
- Page sizes: A4 portrait and landscape, A5 portrait and landscape, till slips, CR80 cards.

**Smoke subset.** The `smoke` column picks one image per kind × capture, 198 images in all. Run it first: it
covers everything in about 5% of the time.

## Truth files

`truth/<id>.json` contains:

| Field | Meaning |
|---|---|
| `text` | Reference transcription in reading order: rows top to bottom; runs on the same row joined by a space. |
| `lines[]` | Every horizontally contiguous run of text. Each has `text`, `quad` (4 corners in the image, after capture), and `hand` (per word: 1 = handwritten). `clipped` is set if a corner falls outside the image. |
| `key_values[]` | Every value from the structured record that is printed on the page exactly as stored: names, dates, IDs, amounts, drug names, lab values. These are what the app needs to read. |
| `document` | The generator's structured record: medications, lab results, bill items, ... |
| `checkboxes[]` | For forms: group, option, checked, and the box's `quad`. |
| `ignore_text` | Stamp text. Scoring neither requires it nor penalises it. |
| `capture`, `capture_meta`, `matrix` | Capture settings, and the 3×3 page-to-image homography. |
| `kind`, `app_doc_type`, `app_supported`, `hand_font`, `bilingual`, `marks` | Labels for breaking results down. |

The transcription is recorded at draw time. Every string the generators draw goes through
`mediscan/synth/textlog.py`, so the truth contains exactly the text on the page: nothing missing, nothing extra.
`tests/test_ocrbench.py` checks the following:

- boxes stay on the ink under every capture type;
- every kind writes complete truth;
- a page scored against its own truth gets 100%;
- builds are deterministic.

## Run the benchmark (GPU machine)

```bash
# Unlimited-OCR: start the server first (see HANDOVER.md), then
python eval/ocr_bench.py run --engine unlimited --url http://127.0.0.1:8001 --subset smoke
python eval/ocr_bench.py run --engine unlimited --url http://127.0.0.1:8001            # the rest; resumable

# PaddleOCR (PP-OCRv5 via PaddleOCR 3.x), in its own environment if its packages conflict with the model's
pip install paddlepaddle-gpu paddleocr        # follow paddlepaddle.org.cn for the CUDA-matched wheel
python eval/ocr_bench.py run --engine paddle --device gpu:0 --subset smoke
python eval/ocr_bench.py run --engine paddle --device gpu:0

python eval/ocr_bench.py run --engine tesseract     # optional CPU baseline (the app's fallback)

python eval/ocr_bench.py score --engines unlimited paddle tesseract --subset smoke
python eval/ocr_bench.py score --engines unlimited paddle tesseract
```

- **Runs are resumable.** Each image's output is written to `ocr_out/bench/<engine>/<id>.json` as soon as it's
  read. Re-running skips finished images. `--retry-errors` redoes failed ones.
- **Partial runs still compare fairly.** `score` uses only images that every listed engine has read, and says
  how many that is.
- **`scripts/ocr_batch.py` output works too.** `--src data/ocr_bench/images --out ocr_out/bench/unlimited` writes
  the same layout, so Unlimited outputs from it (or from a Kaggle run) can be scored directly.
- **Other systems can be added.** Pass `--dir name=path` with one `<id>.json` (`{"text": ...}`) per image, for
  example PaddleOCR-VL or a different Unlimited-OCR prompt.
- **Choose the subset by time.** Unlimited-OCR takes tens of seconds per page on a T4, so 4,000 pages is many
  hours. Paddle and Tesseract take about a second.
- **Useful slices:** `--kinds` and `--captures` pick a slice, for example
  `--captures phone low_quality --kinds rx_handwritten`.
- **PaddleOCR's default model is English (`--lang en`).** It can't read the Hindi lines; the report shows
  Devanagari recall separately so this doesn't distort the totals. `--lang hi` runs Paddle's Hindi model.
- **PaddleOCR settings.** The document-orientation classifier is on by default (it matters for the `rotated`
  pages). `--no-orientation` turns it off and `--unwarp` turns on UVDoc. Unlimited-OCR gets no such
  preprocessing. Report the settings you used alongside the numbers.

Results go to `eval/results/ocr_bench_<subset>.md` (tables), `.json`, and `_pages.csv` (one row per engine ×
image, with the key values each engine missed).

## Metrics

Both the engine output and the reference are reduced to the same tokens:

- Unicode NFKC and lower case;
- split on whitespace;
- punctuation and symbols stripped from the ends of each token. "Name:" = "name", but "140/90", "5.6" and
  "1-0-1" stay whole.

Unlimited-OCR's `<|det|>` / `<|ref|>` tags, HTML tables and Markdown are removed first
(`mediscan/ocr/textmetrics.py`).

| Metric | What it tells you |
|---|---|
| Word recall / precision / F1 | Multiset overlap of tokens, independent of order. This is the headline number: engines lay out tables and columns differently, and order shouldn't decide the winner. |
| Key values read | Share of the page's key values (names, dates, IDs, amounts, drug names, lab values) found whole in the output. Closest to "can the app extract this page". |
| Lines read exactly | Share of reference lines that appear whole in the output. |
| Handwritten / printed words recall | Recall restricted to handwritten or printed words. |
| Numbers recall | Recall on tokens that contain a digit: doses, BP, lab values, amounts, dates. |
| Devanagari words recall | Recall on Hindi words only. |
| CER | Edit distance between the normalised reading-order reference and the output, divided by reference length. Depends on order, so treat it as secondary. The mean caps each page at 100%. |
| Failed pages | Error or timeout, empty output, or a repetition loop. A loop is output more than 3× the page's length, or one 6-gram repeated 8 or more times. |
| Seconds per page | Median and p90 wall time per image, excluding the first (model warm-up). |

The report breaks every metric down by capture, document kind, handwriting font, bilingual pages and
app-supported kinds. It also lists the 20 pages where the first two engines differ most, which is where to start
looking at outputs by hand.

## Baseline so far (laptop, Tesseract, smoke subset)

Tesseract 5 with the app's settings (`--psm 11`) on the 198-image smoke subset (`eval/results/ocr_bench_smoke.md`):

| Metric | Result |
|---|---|
| Word F1 | 62.2 |
| Key values read | 43.5 |
| Handwritten recall | 44.2 |
| Seconds per page (median) | 0.8 |

On the official formats, word F1 / key values read / handwritten recall were 59 / 30 / 18 for the claim form
(capitals in boxes are hard for it), 59 / 42 / 51 for the medical certificate and 48 / 27 / 25 for the MCP card.

By capture, word F1 ranged from 88 on digital pages down to about 20 on WhatsApp-quality images and 2 on rotated
pages (Tesseract has no orientation step). Dense bordered tables were its main weakness: bill items, vaccination
grids and vitals charts. Unlimited-OCR and PaddleOCR numbers need the GPU machine.

**App smoke test** (`eval/app_smoke.py --subset smoke --engine tesseract`, `eval/results/app_smoke_smoke_tesseract.md`):

- **Speed:** all 198 pages went through the pipeline with no exceptions, median about 1.5 s per page.
- **Document type:** right on 157 of 198 (2026-12-04, after the certificate and MCP card parsers and the stricter
  fuzzy match in `engine.classify`; it was 130 just before them). Claim form 7 of 9, medical certificate 7 of 9,
  MCP card 5 of 9.
- **Most misses are pages left `unknown`**, mainly rotated and WhatsApp-quality captures (the app has no
  orientation step yet). Lab reports were missed 7 times, MCP cards 4.
- **Wrong labels remaining:** OPD notes called prescriptions (6), till receipts called payment receipts (3), one
  referral letter called a prescription. Encounter-form and claim-form false matches are gone.
- **A real IRDAI blank, filled in** (`checks/images/claim_form_part_a_real_blank_filled.png`, a low-resolution scan): Tesseract
  can't read even its printed headings, so no section is found and the parser returns no fields. Pages like this
  need Unlimited-OCR.
- Expected types come from `ocrbench.KINDS`, not the manifest, so parsers added after a build count.

## Limits

- **Synthetic handwriting.** It is handwriting fonts with jitter, which is more regular than real doctors'
  handwriting. Handwritten scores are an upper bound on what real pages will give.
- **Geometry.** Only homographies are simulated (rotation, perspective, scale). There is no page curl or crumple
  warp, which keeps the boxes exact.
- **Stamps.** Stamp text and signatures overlap real text only when no free space is found; stamp text is
  excluded from scoring.
- **Single pages only.** Multi-page PDFs aren't part of the set; `tests/` covers them separately.
