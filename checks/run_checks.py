"""Run the extraction engine over every document in checks/images and report what it read.

    .venv/bin/python checks/run_checks.py                         # Unlimited-OCR if its server answers, else Tesseract
    .venv/bin/python checks/run_checks.py --engine tesseract
    .venv/bin/python checks/run_checks.py --engine unlimited --url http://GPU-HOST:8001
    .venv/bin/python checks/run_checks.py --only claim_form       # names containing this text
    # on the GPU machine: also save every Unlimited-OCR page reading, so it can be replayed without the GPU
    .venv/bin/python checks/run_checks.py --engine unlimited --save-ocr ocr_cache/unlimited
    # anywhere: replay those saved readings (pages without one are read with Tesseract)
    .venv/bin/python checks/run_checks.py --engine tesseract --cache ocr_cache/unlimited

For each document:
  - type: the document type the engine reported, and whether it is the one expected
    ("unknown" is expected for the kinds the app doesn't parse);
  - fields: how many fields came back with a value (0 = EMPTY);
  - key values: how many values from the answer key (names, dates, IDs, amounts, drugs, ...) appear in what the
    engine extracted - fields and tables, not just the OCR text.

Writes checks/results_<engine>.md. Exit code 1 if any supported document came back with the wrong type or EMPTY.
"""
import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from mediscan.extract.engine import Engine  # noqa: E402
from mediscan.ocr.textmetrics import contains, norm  # noqa: E402


def extracted_text(r) -> str:
    """Every value the engine extracted (fields + table cells), as one normalised string."""
    parts = []
    for f in r.fields.values():
        v = f.get("value")
        parts += [str(x) for x in v] if isinstance(v, list) else [str(v)] if v not in (None, "") else []
    for rows in r.tables.values():
        for row in rows:
            if isinstance(row, dict):
                parts += [str(x) for k, x in row.items() if k not in ("box", "conf") and x not in (None, "")]
    return norm(" | ".join(parts))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--engine", default="auto", choices=["auto", "tesseract", "unlimited"])
    ap.add_argument("--url", default="http://127.0.0.1:8001", help="Unlimited-OCR server")
    ap.add_argument("--only", default="", help="check only documents whose name contains this")
    ap.add_argument("--save-ocr", type=Path, help="write each Unlimited-OCR page reading here (<sha256>.json)")
    ap.add_argument("--cache", type=Path, help="use saved Unlimited-OCR readings from here when a page has one")
    a = ap.parse_args()
    eng = Engine(ocr=a.engine, unlimited_url=a.url, save_dir=a.save_ocr,
                 cache_dir=a.cache if a.cache and a.cache.is_dir() else None)
    tag = a.engine + ("_cached" if a.cache else "")
    rows, bad = [], 0
    for f in sorted((HERE / "images").iterdir()):
        if a.only not in f.name:
            continue
        tp = HERE / "truth" / f"{f.stem}.json"
        truth = json.loads(tp.read_text(encoding="utf-8")) if tp.is_file() else {}
        t0 = time.perf_counter()
        r = eng.process(f.read_bytes(), f.name)
        secs = time.perf_counter() - t0
        filled = {k: v for k, v in r.fields.items() if v.get("value") not in (None, "", [])}
        want = truth.get("app_doc_type") or ("claim_form" if "claim_form" in f.stem else "?")
        supported = truth.get("app_supported", want not in ("unknown", "?"))
        kv = truth.get("key_values", [])
        text = extracted_text(r)
        hit = sum(1 for k in kv if contains(text, k["value"]))
        type_ok = r.doc_type == want if want != "?" else None
        empty = supported and not filled
        status = "OK" if (type_ok is not False and not empty) else ("EMPTY" if empty else "WRONG TYPE")
        if not supported and r.doc_type == "unknown":
            status = "OK (not parsed)"
        bad += status in ("EMPTY", "WRONG TYPE")
        rows.append((f.name, want, r.doc_type, status, len(filled), f"{hit}/{len(kv)}" if kv else "-",
                     r.engine, f"{secs:.1f}", ", ".join(list(filled)[:6])))
        print(f"{status:16s} {f.name:40s} {r.doc_type:24s} fields {len(filled):3d}  key values {rows[-1][5]:>7s}  {secs:5.1f}s",
              flush=True)
    head = "| Document | Expected type | Got | Status | Fields | Key values found | Engine | Seconds | First fields |"
    md = [f"# Check results ({tag})", "", f"{len(rows)} documents, {bad} wrong type or empty.", "", head,
          "|" + "---|" * 9]
    md += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    out = HERE / f"results_{tag}.md"
    out.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\n{bad} problem(s). Wrote {out}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
