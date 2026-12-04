"""Benchmark OCR engines (Unlimited-OCR, PaddleOCR, Tesseract) on the synthetic benchmark set.

Build the set first:  python -m mediscan.synth.ocrbench --out data/ocr_bench --n 4000

1. Run each engine (resumable: images that already have output are skipped; Ctrl-C and re-run any time).
   python eval/ocr_bench.py run --engine unlimited --url http://127.0.0.1:8001   # ocr_server/server.py running
   python eval/ocr_bench.py run --engine paddle [--device gpu:0] [--lang en]
   python eval/ocr_bench.py run --engine tesseract
   Add --subset smoke for the ~200-image stratified subset first (Unlimited-OCR takes seconds per page).
   Outputs: ocr_out/bench/<engine>/<id>.json  {"text", "plain", "ms", "engine"} or {"error", ...}
   (scripts/ocr_batch.py --src data/ocr_bench/images --out ocr_out/bench/unlimited writes the same layout.)

2. Score:
   python eval/ocr_bench.py score --engines unlimited paddle tesseract [--subset smoke]
   -> eval/results/ocr_bench_<subset>.md / .json / _pages.csv
   Pages are compared on the images every listed engine has output for, so partial runs stay fair.

Metrics (see docs/OCR_BENCHMARK.md): word recall / precision / F1 (order-free), CER on the reading-order
text, key-value recall (names, dates, IDs, amounts, drug names printed on the page), exact line recall,
handwritten vs printed word recall, number recall, Devanagari recall, failure rate (error, empty, or a
repetition loop), and time per page.
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from mediscan.ocr.textmetrics import clean_markup, score_page  # noqa: E402


def load_manifest(data: Path, subset: str, kinds=None, captures=None, limit=None) -> list[dict]:
    rows = [json.loads(l) for l in (data / "manifest.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    if subset == "smoke":
        rows = [r for r in rows if r["smoke"]]
    if kinds:
        rows = [r for r in rows if r["kind"] in kinds]
    if captures:
        rows = [r for r in rows if r["capture"] in captures]
    return rows[:limit] if limit else rows


def read_image(path: Path):
    import cv2
    import numpy as np
    return cv2.imdecode(np.fromfile(str(path), np.uint8), cv2.IMREAD_COLOR)


# ---- run --------------------------------------------------------------------------------------------
def make_runner(args):
    if args.engine == "unlimited":
        import httpx

        def run(path: Path) -> dict:
            r = httpx.post(f"{args.url.rstrip('/')}/ocr", files={"file": (path.name, path.read_bytes())},
                           timeout=args.timeout)
            r.raise_for_status()
            j = r.json()
            return {"text": j["text"], "plain": clean_markup(j["text"]), "server_ms": j.get("ms")}
        return run
    if args.engine == "paddle":
        from mediscan.ocr import paddle
        kw = {"lang": args.lang, "orientation": not args.no_orientation, "unwarp": args.unwarp, "device": args.device}

        def run(path: Path) -> dict:
            page = paddle.run(read_image(path), **kw)
            return {"text": page.raw, "plain": page.text}
        return run
    if args.engine == "tesseract":
        from mediscan.ocr import tesseract

        def run(path: Path) -> dict:
            page = tesseract.run(read_image(path), psm=args.psm)
            return {"text": page.raw, "plain": page.text}
        return run
    raise SystemExit(f"unknown engine {args.engine}")


def cmd_run(args) -> None:
    rows = load_manifest(args.data, args.subset, args.kinds, args.captures, args.limit)
    out = args.out or ROOT / "ocr_out" / "bench" / args.engine
    out.mkdir(parents=True, exist_ok=True)
    run = make_runner(args)
    todo = []
    for r in rows:
        dest = out / f"{r['id']}.json"
        if dest.exists() and not args.force:
            if not (args.retry_errors and "error" in json.loads(dest.read_text(encoding="utf-8"))):
                continue
        todo.append(r)
    print(f"{args.engine}: {len(rows)} images selected, {len(rows) - len(todo)} already done, {len(todo)} to run")
    t_start, failed = time.time(), 0
    for n, r in enumerate(todo, 1):
        t0 = time.perf_counter()
        try:
            res = run(args.data / r["file"])
        except KeyboardInterrupt:
            raise
        except Exception as e:  # noqa: BLE001 - recorded and scored as a failed page
            res = {"error": f"{type(e).__name__}: {e}"[:500]}
            failed += 1
        res.update({"engine": args.engine, "ms": int((time.perf_counter() - t0) * 1000), "first": n == 1})
        (out / f"{r['id']}.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
        if n % 10 == 0 or n == len(todo) or "error" in res:
            rate = (time.time() - t_start) / n
            print(f"[{n}/{len(todo)}] {r['id']} {res['ms'] / 1000:.1f}s"
                  f"{'  ERROR ' + res['error'][:120] if 'error' in res else ''}  eta {rate * (len(todo) - n) / 60:.0f} min",
                  flush=True)
    print(f"done, {failed} errors")


# ---- score ------------------------------------------------------------------------------------------
def hyp_text(j: dict) -> str | None:
    if "error" in j:
        return None
    return j["plain"] if "plain" in j else clean_markup(j.get("text", ""))


SUMS = ["ref_tokens", "hyp_tokens", "tp", "hand_m", "hand_n", "print_m", "print_n", "num_m", "num_n", "deva_m",
        "deva_n", "lines_n", "lines_hit", "kv_n", "kv_hit", "chars", "edits"]


def aggregate(pages: list[dict]) -> dict:
    s = {k: sum(p[k] for p in pages) for k in SUMS}
    rec, prec = s["tp"] / max(1, s["ref_tokens"]), s["tp"] / max(1, s["hyp_tokens"])
    ms = sorted(p["ms"] for p in pages if p.get("ms") is not None and not p.get("first"))
    ratio = lambda a, b: (s[a] / s[b]) if s[b] else None  # noqa: E731
    return {
        "pages": len(pages), "word_recall": rec, "word_precision": prec,
        "word_f1": 2 * rec * prec / max(1e-9, rec + prec),
        "cer_mean": statistics.fmean(min(1.0, p["cer"]) for p in pages) if pages else None,
        "cer_median": statistics.median(p["cer"] for p in pages) if pages else None,
        "key_value_recall": ratio("kv_hit", "kv_n"), "line_recall": ratio("lines_hit", "lines_n"),
        "hand_recall": ratio("hand_m", "hand_n"), "print_recall": ratio("print_m", "print_n"),
        "number_recall": ratio("num_m", "num_n"), "deva_recall": ratio("deva_m", "deva_n"),
        "failures": sum(p["error"] or p["empty"] or p["runaway"] for p in pages),
        "errors": sum(p["error"] for p in pages), "runaways": sum(p["runaway"] for p in pages),
        "ms_median": statistics.median(ms) if ms else None,
        "ms_p90": ms[min(len(ms) - 1, int(len(ms) * 0.9))] if ms else None,
    }


def pct(x) -> str:
    return "-" if x is None else f"{100 * x:.1f}"


def cmd_score(args) -> None:
    rows = load_manifest(args.data, args.subset, args.kinds, args.captures, args.limit)
    dirs = {e: ROOT / "ocr_out" / "bench" / e for e in args.engines}
    for spec in args.dir or []:
        name, _, path = spec.partition("=")
        dirs[name] = Path(path)
    have = {e: {p.stem for p in d.glob("*.json")} if d.exists() else set() for e, d in dirs.items()}
    common = [r for r in rows if all(r["id"] in have[e] for e in dirs)]
    for e in dirs:
        print(f"{e}: output for {sum(r['id'] in have[e] for r in rows)}/{len(rows)} selected images")
    if not common:
        sys.exit("no image has output from every engine yet")
    print(f"scoring {len(common)} images common to: {', '.join(dirs)}")
    per = defaultdict(list)
    for r in common:
        truth = json.loads((args.data / "truth" / f"{r['id']}.json").read_text(encoding="utf-8"))
        for e, d in dirs.items():
            j = json.loads((d / f"{r['id']}.json").read_text(encoding="utf-8"))
            hyp = hyp_text(j)
            sc = score_page(truth, hyp or "", truth.get("ignore_text"))
            sc.update({"id": r["id"], "kind": r["kind"], "capture": r["capture"], "hand_font": r["hand_font"] or "none",
                       "bilingual": r["bilingual"], "app_supported": r["app_supported"], "error": hyp is None,
                       "ms": j.get("ms"), "first": j.get("first", False)})
            if hyp is None:
                sc["empty"] = True
            per[e].append(sc)
    report = {"images": len(common), "subset": args.subset, "engines": list(dirs), "overall": {}, "by": {}}
    for e in dirs:
        report["overall"][e] = aggregate(per[e])
    for dim in ("capture", "kind", "hand_font", "bilingual", "app_supported"):
        report["by"][dim] = {}
        for e in dirs:
            groups = defaultdict(list)
            for p in per[e]:
                groups[str(p[dim])].append(p)
            for g, ps in groups.items():
                report["by"][dim].setdefault(g, {})[e] = aggregate(ps)
    # head to head: per-page F1 gap between the first two engines
    gaps = []
    if len(dirs) >= 2:
        a, b = list(dirs)[:2]
        f1 = lambda p: 2 * p["recall"] * p["precision"] / max(1e-9, p["recall"] + p["precision"])  # noqa: E731
        wins = [0, 0, 0]
        for pa, pb in zip(per[a], per[b]):
            d = f1(pa) - f1(pb)
            wins[0 if d > 0.02 else 1 if d < -0.02 else 2] += 1
            gaps.append((d, pa["id"], pa["kind"], pa["capture"], f1(pa), f1(pb)))
        report["head_to_head"] = {"a": a, "b": b, "a_better": wins[0], "b_better": wins[1], "tie": wins[2]}
        gaps.sort()
    out = ROOT / "eval" / "results"
    out.mkdir(parents=True, exist_ok=True)
    stem = f"ocr_bench_{args.subset}" + (f"_{args.tag}" if args.tag else "")
    (out / f"{stem}.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    with (out / f"{stem}_pages.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["engine", "id", "kind", "capture", "hand_font", "word_recall", "word_precision", "cer",
                    "key_values_hit", "key_values", "hand_recall", "failed", "ms", "missed_key_values"])
        for e in dirs:
            for p in per[e]:
                w.writerow([e, p["id"], p["kind"], p["capture"], p["hand_font"], f"{p['recall']:.4f}",
                            f"{p['precision']:.4f}", f"{p['cer']:.4f}", p["kv_hit"], p["kv_n"],
                            f"{p['hand_m'] / p['hand_n']:.4f}" if p["hand_n"] else "",
                            int(p["error"] or p["empty"] or p["runaway"]), p["ms"], " | ".join(p["missed_kv"])])
    md = markdown(report, gaps)
    (out / f"{stem}.md").write_text(md, encoding="utf-8")
    print(md)
    print(f"written: eval/results/{stem}.md, .json, _pages.csv")


def markdown(rep: dict, gaps: list) -> str:
    E = rep["engines"]
    head = "| | " + " | ".join(E) + " |\n|---|" + "---|" * len(E)
    L = [f"# OCR benchmark ({rep['subset']}, {rep['images']} images)", "",
         "Same images for every engine. Percentages; CER is lower-is-better. See docs/OCR_BENCHMARK.md.", "",
         "## Overall", "", head]
    o = rep["overall"]
    for key, label in [("word_f1", "Word F1"), ("word_recall", "Word recall"), ("word_precision", "Word precision"),
                       ("key_value_recall", "Key values read (names, dates, IDs, amounts, drugs)"),
                       ("line_recall", "Lines read exactly"), ("print_recall", "Printed words recall"),
                       ("hand_recall", "Handwritten words recall"), ("number_recall", "Numbers recall"),
                       ("deva_recall", "Devanagari words recall"), ("cer_mean", "CER, mean (capped at 100)"),
                       ("cer_median", "CER, median")]:
        L.append(f"| {label} | " + " | ".join(pct(o[e][key]) for e in E) + " |")
    L.append("| Failed pages (error / empty / repetition loop) | " +
             " | ".join(f"{o[e]['failures']} ({o[e]['errors']} / - / {o[e]['runaways']})" for e in E) + " |")
    L.append("| Seconds per page, median / p90 | " + " | ".join(
        "-" if o[e]["ms_median"] is None else f"{o[e]['ms_median'] / 1000:.1f} / {o[e]['ms_p90'] / 1000:.1f}" for e in E) + " |")
    if "head_to_head" in rep:
        h = rep["head_to_head"]
        L += ["", f"Per page (word F1, 2-point margin): {h['a']} better on {h['a_better']}, {h['b']} better on "
                  f"{h['b_better']}, tie on {h['tie']}."]
    for dim, title in [("capture", "By capture"), ("kind", "By document kind"), ("hand_font", "By handwriting font"),
                       ("bilingual", "Bilingual (Hindi + English) pages"), ("app_supported", "Kinds the app parses")]:
        L += ["", f"## {title}", "", "Word F1 / key values read / handwritten recall", "",
              "| | pages | " + " | ".join(E) + " |", "|---|---|" + "---|" * len(E)]
        for g, by_e in sorted(rep["by"][dim].items()):
            n = next(iter(by_e.values()))["pages"]
            L.append(f"| {g} | {n} | " + " | ".join(
                f"{pct(by_e[e]['word_f1'])} / {pct(by_e[e]['key_value_recall'])} / {pct(by_e[e]['hand_recall'])}" for e in E) + " |")
    if gaps:
        a, b = rep["head_to_head"]["a"], rep["head_to_head"]["b"]
        L += ["", f"## Largest differences (word F1, {a} vs {b})", "", "| image | kind | capture | " + a + " | " + b + " |",
              "|---|---|---|---|---|"]
        for d, i, k, c, fa, fb in gaps[:10] + gaps[-10:]:
            L.append(f"| {i} | {k} | {c} | {pct(fa)} | {pct(fb)} |")
    return "\n".join(L) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("run", "score"):
        p = sub.add_parser(name)
        p.add_argument("--data", type=Path, default=ROOT / "data" / "ocr_bench")
        p.add_argument("--subset", choices=["all", "smoke"], default="all")
        p.add_argument("--kinds", nargs="*")
        p.add_argument("--captures", nargs="*")
        p.add_argument("--limit", type=int)
    r = sub.choices["run"]
    r.add_argument("--engine", required=True, choices=["unlimited", "paddle", "tesseract"])
    r.add_argument("--out", type=Path)
    r.add_argument("--url", default="http://127.0.0.1:8001")
    r.add_argument("--timeout", type=float, default=600)
    r.add_argument("--lang", default="en", help="PaddleOCR language model (en, hi, devanagari, ...)")
    r.add_argument("--device", help="PaddleOCR device, e.g. gpu:0 or cpu")
    r.add_argument("--no-orientation", action="store_true", help="PaddleOCR: skip the page orientation classifier")
    r.add_argument("--unwarp", action="store_true", help="PaddleOCR: enable UVDoc unwarping")
    r.add_argument("--psm", type=int, default=11, help="Tesseract page segmentation mode (app uses 11)")
    r.add_argument("--force", action="store_true")
    r.add_argument("--retry-errors", action="store_true")
    s = sub.choices["score"]
    s.add_argument("--engines", nargs="*", default=["unlimited", "paddle"])
    s.add_argument("--dir", nargs="*", help="extra outputs as name=path (e.g. paddle_vl=ocr_out/bench/paddle_vl)")
    s.add_argument("--tag", help="suffix for the result file names")
    args = ap.parse_args()
    cmd_run(args) if args.cmd == "run" else cmd_score(args)


if __name__ == "__main__":
    main()
