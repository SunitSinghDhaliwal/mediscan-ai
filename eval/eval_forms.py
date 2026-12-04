"""Field-level accuracy of the form extractor against the synthetic ground truth.

    python eval/eval_forms.py --data demo/data/forms                                   # Tesseract (CPU)
    python eval/eval_forms.py --data demo/data/forms --engine unlimited [--url http://127.0.0.1:8001]
    python eval/eval_forms.py --data demo/data/forms --ocr-dir ocr_cache/unlimited_by_path/forms

Default: Tesseract runs locally. --engine unlimited sends each form to the running ocr_server (GPU machine).
--ocr-dir reads page OCR saved by an earlier run (scripts/ocr_batch.py or the Kaggle notebook, one <id>.json per
form). Writes eval/results/forms_<engine>.json + .md
"""
import argparse
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

import cv2
from rapidfuzz.distance import Levenshtein

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mediscan.extract.forms import extract_form  # noqa: E402
from mediscan.ocr import tesseract, unlimited  # noqa: E402
from mediscan.ocr.base import OcrPage  # noqa: E402
from mediscan.ocr.unlimited import parse as parse_unlimited  # noqa: E402


def normv(v) -> str:
    if isinstance(v, list):
        return "|".join(sorted(x.lower() for x in v))
    return " ".join(str(v).lower().replace(",", "").replace("-", "/").split())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=Path("data/synthetic/forms"))
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--ocr-dir", type=Path)
    ap.add_argument("--engine", choices=["tesseract", "unlimited"], default="tesseract")
    ap.add_argument("--url", default="http://127.0.0.1:8001", help="ocr_server address for --engine unlimited")
    ap.add_argument("--out", type=Path, default=Path("eval/results"))
    args = ap.parse_args()
    files = sorted(args.data.glob("emr_*.json"))[: args.n]
    stats = defaultdict(lambda: {"n": 0, "exact": 0, "chars": 0, "edits": 0})
    boxes = defaultdict(lambda: {"n": 0, "ok": 0})
    by_font = defaultdict(lambda: {"n": 0, "exact": 0})
    review = {"flagged": 0, "flagged_wrong": 0, "passed": 0, "passed_wrong": 0}
    engine = "tesseract"
    t0 = time.time()
    for f in files:
        truth = json.loads(f.read_text())
        img = cv2.imread(str(f.with_suffix(".jpg")))
        if args.ocr_dir:
            raw = json.loads((args.ocr_dir / f.name).read_text())
            page = parse_unlimited(raw["text"], img.shape[1], img.shape[0])
            engine = "unlimited"
            res = extract_form(img, page, truth["template"], zone_ocr=False)
        elif args.engine == "unlimited":
            page = unlimited.run(f.with_suffix(".jpg").read_bytes(), f.with_suffix(".jpg").name, args.url,
                                 img.shape[1], img.shape[0], timeout=900)
            engine = "unlimited"
            res = extract_form(img, page, truth["template"], zone_ocr=False)
        else:
            page = tesseract.run(img)
            res = extract_form(img, page, truth["template"], zone_ocr=True)
        tpl = truth["template"]
        for key, tv in truth["values"].items():
            if key not in res["fields"]:
                continue
            got = res["fields"][key]
            if "options" in got:
                for o in got["options"]:
                    want = (o["option"] in tv) if isinstance(tv, list) else (o["option"] == tv)
                    boxes[tpl]["n"] += 1
                    boxes[tpl]["ok"] += int(o["checked"] == want)
                continue
            if key in ("diagnoses", "procedures", "immunizations", "allergies", "prescriptions") and tpl == "encounter_form_child":
                continue  # scored per cell
            a, b = normv(tv), normv(got["value"])
            s = stats[(tpl, key.split(".")[0] if key.startswith(("vitals", "iv")) else key)]
            s["n"] += 1
            ok = a == b
            s["exact"] += ok
            s["chars"] += max(1, len(a))
            s["edits"] += Levenshtein.distance(a, b)
            by_font[truth["hand_font"]]["n"] += 1
            by_font[truth["hand_font"]]["exact"] += ok
            flagged = got["conf"] < 0.8
            review["flagged" if flagged else "passed"] += 1
            if not ok:
                review["flagged_wrong" if flagged else "passed_wrong"] += 1
    secs = time.time() - t0
    tot = {"n": sum(s["n"] for s in stats.values()), "exact": sum(s["exact"] for s in stats.values()),
           "chars": sum(s["chars"] for s in stats.values()), "edits": sum(s["edits"] for s in stats.values())}
    out = {"engine": engine, "forms": len(files), "seconds_per_form": round(secs / max(1, len(files)), 2),
           "field_exact": round(tot["exact"] / tot["n"], 4), "cer": round(tot["edits"] / tot["chars"], 4),
           "checkbox_acc": {k: round(v["ok"] / v["n"], 4) for k, v in boxes.items()},
           "by_font": {k: round(v["exact"] / v["n"], 4) for k, v in by_font.items()},
           "review": review,
           "fields": {f"{t}:{k}": {"n": s["n"], "exact": round(s["exact"] / s["n"], 3),
                                    "cer": round(s["edits"] / s["chars"], 3)} for (t, k), s in sorted(stats.items())}}
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / f"forms_{engine}.json").write_text(json.dumps(out, indent=1))
    pw = review["passed_wrong"] / max(1, review["passed"])
    md = [f"# Form extraction accuracy ({engine}, {len(files)} forms)", "",
          f"- Field exact match: **{out['field_exact']:.1%}**, character error rate **{out['cer']:.1%}**",
          f"- Checkbox accuracy: " + ", ".join(f"{k} {v:.1%}" for k, v in out["checkbox_acc"].items()),
          f"- Sent to review (confidence < 0.8): {review['flagged']} of {review['flagged'] + review['passed']} fields;"
          f" errors that slipped through unflagged: {review['passed_wrong']} ({pw:.1%} of auto-accepted fields)",
          f"- Speed: {out['seconds_per_form']} s per form", "", "| Handwriting font | Exact match |", "|---|---|"]
    md += [f"| {k} | {v:.1%} |" for k, v in sorted(out["by_font"].items())]
    md += ["", "| Template : field | n | Exact | CER |", "|---|---|---|---|"]
    md += [f"| {k} | {v['n']} | {v['exact']:.1%} | {v['cer']:.1%} |" for k, v in out["fields"].items()]
    (args.out / f"forms_{engine}.md").write_text("\n".join(md) + "\n")
    print("\n".join(md[:6]))


if __name__ == "__main__":
    main()
