"""Push benchmark images through the app's extraction engine and check nothing breaks.

    python eval/app_smoke.py --subset smoke --engine tesseract          # laptop
    python eval/app_smoke.py --subset all --engine unlimited            # GPU machine, ocr_server running

For every image: no exception, a result within the time limit, and the document type the app reports
(engine.classify) against the expected one. Kinds the app has no parser for (radiology report, pharmacy invoice,
...) should come back "unknown": kept and shown, not mislabelled. -> eval/results/app_smoke_<subset>.md / .csv
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
import traceback
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))
from mediscan.extract.engine import Engine  # noqa: E402
from ocr_bench import load_manifest  # noqa: E402
from mediscan.synth.ocrbench import KINDS  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, default=ROOT / "data" / "ocr_bench")
    ap.add_argument("--subset", choices=["all", "smoke"], default="smoke")
    ap.add_argument("--engine", default="tesseract", help="tesseract | unlimited | auto")
    ap.add_argument("--url", default="http://127.0.0.1:8001")
    ap.add_argument("--cache", type=Path, help="Unlimited-OCR cache dir (see scripts/import_kaggle_ocr.py)")
    ap.add_argument("--kinds", nargs="*")
    ap.add_argument("--captures", nargs="*")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--slow", type=float, default=120, help="seconds after which a page counts as too slow")
    args = ap.parse_args()
    rows = load_manifest(args.data, args.subset, args.kinds, args.captures, args.limit)
    eng = Engine(ocr=args.engine, unlimited_url=args.url, cache_dir=args.cache)
    out = ROOT / "eval" / "results"
    out.mkdir(parents=True, exist_ok=True)
    results = []
    for n, r in enumerate(rows, 1):
        path = args.data / r["file"]
        t0 = time.perf_counter()
        # expected type from the code, not the manifest: a parser added after the set was built counts
        rec = {"id": r["id"], "kind": r["kind"], "capture": r["capture"], "expected": KINDS[r["kind"]][1]}
        try:
            res = eng.process(path.read_bytes(), path.name)
            rec.update(got=res.doc_type, fields=len(res.fields), review=len(res.needs_review), engine=res.engine,
                       error="")
        except Exception as e:  # noqa: BLE001
            rec.update(got="", fields=0, review=0, engine="", error=f"{type(e).__name__}: {e}")
            traceback.print_exc()
        rec["s"] = round(time.perf_counter() - t0, 2)
        rec["ok_type"] = rec["got"] == rec["expected"]
        results.append(rec)
        print(f"[{n}/{len(rows)}] {r['id']:<32} {r['capture']:<11} want {rec['expected']:<22} got {rec['got'] or 'ERROR':<22}"
              f" {rec['s']:.1f}s", flush=True)
    stem = f"app_smoke_{args.subset}_{args.engine}"
    with (out / f"{stem}.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(results[0]))
        w.writeheader()
        w.writerows(results)
    errors = [x for x in results if x["error"]]
    slow = [x for x in results if x["s"] > args.slow]
    by_kind = defaultdict(lambda: [0, 0])
    by_cap = defaultdict(lambda: [0, 0])
    for x in results:
        by_kind[x["kind"]][0] += 1
        by_kind[x["kind"]][1] += x["ok_type"]
        by_cap[x["capture"]][0] += 1
        by_cap[x["capture"]][1] += x["ok_type"]
    confusion = Counter((x["expected"], x["got"]) for x in results if not x["ok_type"] and not x["error"])
    L = [f"# App smoke test ({args.subset}, {len(results)} images, OCR: {args.engine})", "",
         f"- Exceptions: {len(errors)}", f"- Slower than {args.slow:.0f} s: {len(slow)}",
         f"- Document type as expected: {sum(x['ok_type'] for x in results)}/{len(results)}", "",
         "| kind | images | type as expected |", "|---|---|---|"]
    L += [f"| {k} | {n} | {ok} |" for k, (n, ok) in sorted(by_kind.items())]
    L += ["", "| capture | images | type as expected |", "|---|---|---|"]
    L += [f"| {k} | {n} | {ok} |" for k, (n, ok) in sorted(by_cap.items())]
    L += ["", "Most common wrong types (expected -> got):", ""]
    L += [f"- {a} -> {b}: {c}" for (a, b), c in confusion.most_common(15)]
    if errors:
        L += ["", "Exceptions:", ""] + [f"- {x['id']}: {x['error'][:200]}" for x in errors[:30]]
    md = "\n".join(L) + "\n"
    (out / f"{stem}.md").write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
