# emr-form-parser

Turns OCR output of medical forms (HTML tables, Markdown tables or plain text, with
ticked / crossed / filled checkboxes) into structured JSON. Pure Python 3.10+, no dependencies.

```bash
python -m emr_parser form.html                                    # every field found, generic keys
python -m emr_parser form.html --generic                          # + sections, options, follow-up links
python -m emr_parser form.html -s schemas/patient_intake.json     # fixed output keys
python -m emr_parser form.html -s schemas/patient_intake.json --unmapped
```

```python
from emr_parser import parse
record = parse(ocr_text, "schemas/patient_intake.json")
```

## How it works

| Stage | Module | Does |
|---|---|---|
| 1. Checkboxes | `checkboxes.py` | `☒ ☑ ✔ ● [x] (x) :selected:` → CHECKED, `□ ☐ ○ [ ] ( ) :unselected:` → UNCHECKED |
| 2. Grid | `grid.py` | HTML `<table>` / Markdown `\| a \| b \|` / plain lines → rows of cells; strips `<\|det\|>` OCR tags and `____` blanks |
| 3. Extract | `extract.py` | cells → `Field`s with no knowledge of the form: headings, `Label: value`, checkbox groups, "If yes, …" follow-ups |
| 4. Map | `schema.py` | generic fields → your output keys, via a JSON rule file |

Layout cases stage 3 handles: `Label: □A ☒B`, `Question? □Yes ☒No`, unlabeled groups (`□Male ☒Female`),
a label in one cell with its boxes in the next, a prompt on one row with its boxes on the next
(`High-risk conditions? (Check all that apply)`), several pairs in one cell (`State: ND Zip: 63984`),
two-column `Label | Value` tables, and a ticked box OCR'd as a plain `X`.

## Supporting a new form

Write a schema in `schemas/`; no code changes. Each rule names an output key and how to find it:

```json
{"key": "emergency_contact_phone", "match": [
  {"labels": ["emergency phone"]},
  {"labels": ["phone"], "same_row": ["emergency"]}
]}
```

`type`: `text` | `choice` | `yesno` | `multi`. Matchers: `labels` (exact, normalized), `contains`
(substring), `options` (for unlabeled checkbox groups), `section`, `same_row`.
`detail_of: "<key>"` takes the "If yes, …" answer of another rule's question.
Run with `--unmapped` to see what the form has that the schema does not claim yet.

## Tests

```bash
python -m pytest
```

## Limitations

- A data grid (e.g. a medication list with columns Drug | Dose | Frequency) is read as label/value
  pairs, not as a table of records.
- A single-cell row containing only a short phrase is treated as a section heading.
- Handwritten values are only as good as the OCR.
