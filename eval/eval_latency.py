"""Per-stage processing time (preprocess, OCR, parse, and the optional BioClinicalBERT check) on the demo
papers, grouped by document type - the measured numbers for the latency requirements.

    python eval/eval_latency.py                          # Tesseract on this computer
    python eval/eval_latency.py --engine unlimited --url http://GPU-HOST:8001   # on/next to the GPU machine
    python eval/eval_latency.py --limit 3                # quick run: 3 papers per type

Writes eval/results/latency_<engine>.md and .json. Times are wall-clock milliseconds from Engine.process; the
first paper also pays for loading Tesseract / the model, so medians are reported alongside the mean.
"""
import argparse
import glob
import json
import platform
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from mediscan.extract.engine import Engine  # noqa: E402

STAGES = ["preprocess", "ocr", "parse", "bert"]


def pct(xs: list[int], q: float) -> int:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))] if xs else 0


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--engine", default="tesseract", choices=["tesseract", "unlimited", "auto"])
    ap.add_argument("--url", default="http://127.0.0.1:8001", help="Unlimited-OCR server")
    ap.add_argument("--data", default=str(ROOT / "demo" / "data"))
    ap.add_argument("--limit", type=int, default=0, help="papers per document type (0 = all)")
    ap.add_argument("--bert", action="store_true", help="include the BioClinicalBERT check")
    a = ap.parse_args()

    term_check = None
    if a.bert:
        from mediscan.extract.clinical_bert import ClinicalBert
        term_check = ClinicalBert()
    eng = Engine(ocr=a.engine, unlimited_url=a.url, term_check=term_check)

    files = sorted(f for f in glob.glob(f"{a.data}/**/*", recursive=True)
                   if f.lower().endswith((".jpg", ".jpeg", ".png", ".pdf")) and "/truth/" not in f)
    rows: dict[str, list[dict]] = defaultdict(list)
    t_all = time.perf_counter()
    for f in files:
        r = eng.process(Path(f).read_bytes(), Path(f).name)
        if a.limit and len(rows[r.doc_type]) >= a.limit:
            continue
        rows[r.doc_type].append({"file": str(Path(f).relative_to(ROOT)) if f.startswith(str(ROOT)) else f,
                                 "total": r.ms, "engine": r.engine, "pages": r.pages, **r.timings})
        print(f"{r.doc_type:24s} {r.ms:6d} ms  {r.timings}  {Path(f).name}", flush=True)

    head = ["Document type", "n", "median total", "p90 total"] + [f"median {s}" for s in STAGES if any(
        s in x for v in rows.values() for x in v)]
    lines = [f"# Processing time per paper ({a.engine})", "",
             f"{platform.node()} - {platform.processor() or platform.machine()} - Python {platform.python_version()}. "
             f"{sum(map(len, rows.values()))} papers, {time.perf_counter() - t_all:.0f} s in all. Milliseconds.", "",
             "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    every = [x for v in rows.values() for x in v]
    for name, xs in sorted(rows.items()) + [("All papers", every)]:
        tot = [x["total"] for x in xs]
        cells = [name, str(len(xs)), str(int(statistics.median(tot))), str(pct(tot, 0.9))]
        for s in STAGES:
            if any(s in x for x in every):
                vals = [x.get(s, 0) for x in xs]
                cells.append(str(int(statistics.median(vals))))
        lines.append("| " + " | ".join(cells) + " |")
    out = ROOT / "eval" / "results" / f"latency_{a.engine}"
    out.with_suffix(".md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    out.with_suffix(".json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    print("\n".join(lines))
    print(f"\nwrote {out}.md / .json")


if __name__ == "__main__":
    main()
