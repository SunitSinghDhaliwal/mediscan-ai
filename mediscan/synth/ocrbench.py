"""Build the MediScan OCR benchmark / app test set: ~4000 page images covering every kind of paper a patient or
hospital might upload, each captured the way it would reach the app, with a full transcription.

    python -m mediscan.synth.ocrbench --out data/ocr_bench --n 4000 --workers 8

data/ocr_bench/
  images/<id>.jpg|png     the page as uploaded (scan, phone photo, fax, ...)
  truth/<id>.json         full transcription: every text line with its 4-corner box in the image, which words
                          are handwritten, the reading-order text, the document's structured fields, the
                          key values printed on the page, checkbox states (forms), capture settings
  manifest.csv / .jsonl   one row per image (document kind, capture, handwriting font, smoke subset, ...)
  README.md               counts and how to use it

Every image is generated from (seed, index) alone, so the same command gives the same set on any machine and
any number of workers. `--only-smoke` builds just the ~200-image stratified subset (one per kind x capture).
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import random
import shutil
import sys
import time
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

from ..ocr.textmetrics import contains, norm
from . import capture
from .capture import PROFILES
from .catalog import ADMISSIONS, EPISODES
from .clinical import random_scenario
from .docs import discharge, intake, lab_report, make_person, prescription
from .encounter import adult, child
from .extra_docs import BUILDERS as EXTRA_DOCS
from .insurance import make_claim
from .official import BUILDERS as OFFICIAL
from .textlog import lines as to_lines
from .textlog import reading_text

# kind -> (share weight, doc type the app should report (engine.classify), app has a parser for it).
# Kinds without a parser should come back "unknown": uploaded and kept, not mislabelled.
KINDS = {
    "encounter_adult": (220, "patient_encounter_form", True),
    "encounter_child": (140, "encounter_form_child", True),
    "intake": (200, "intake", True),
    "prescription": (220, "prescription", True),
    "rx_handwritten": (300, "prescription", True),
    "lab_report": (230, "lab_report", True),
    "lab_report_alt": (260, "lab_report", True),
    "discharge_summary": (180, "discharge_summary", True),
    "claim_form": (130, "claim_form", True),
    "policy_schedule": (100, "policy_schedule", True),
    "hospital_bill": (160, "hospital_bill", True),
    "payment_receipt": (100, "payment_receipt", True),
    "opd_notes": (200, "unknown", False),
    "radiology_report": (200, "unknown", False),
    "pharmacy_invoice": (220, "unknown", False),
    "medical_certificate": (140, "medical_certificate", True),
    "referral_letter": (120, "unknown", False),
    "consent_form": (120, "unknown", False),
    "vaccination_card": (120, "vaccination_card", True),
    "vitals_chart": (140, "unknown", False),
    "thermal_receipt": (180, "unknown", False),
    "insurance_ecard": (120, "unknown", False),
}
CLAIM_KINDS = {"claim_form", "policy_schedule", "hospital_bill", "payment_receipt"}
EXTRA = {**EXTRA_DOCS, **OFFICIAL}  # built by extra_docs.py / official.py
BILINGUAL_SHARE = 0.15
SIGNED = {"prescription", "rx_handwritten", "discharge_summary", "medical_certificate", "referral_letter", "consent_form",
          "lab_report", "lab_report_alt", "radiology_report", "pharmacy_invoice", "claim_form", "hospital_bill",
          "payment_receipt", "opd_notes"}
STAMPED = {"payment_receipt", "hospital_bill", "pharmacy_invoice", "medical_certificate", "discharge_summary", "lab_report",
           "lab_report_alt", "claim_form", "rx_handwritten", "radiology_report", "prescription"}
ANNOTATED = {"lab_report", "lab_report_alt", "radiology_report", "discharge_summary", "referral_letter", "hospital_bill",
             "policy_schedule", "prescription"}
STAMP_WORDS = [["PAID"], ["VERIFIED"], ["RECEIVED"], ["ORIGINAL"], ["DUPLICATE"], ["COPY"], ["CANCELLED"],
               ["MEDICAL OFFICER", "REGD. NO."], ["CASH RECEIVED"], ["CHECKED"]]
SKIP_KEYS = {"doc_type", "layout", "kind", "template", "hand_font", "patient_ref", "generic_printed", "part", "format",
             "date_order", "patient_signs_with"}


def plan(n: int, seed: int) -> list[tuple[int, str, str]]:
    """Stratified: each kind gets its share of n, and within a kind the capture profiles get their shares."""
    total = sum(w for w, _, _ in KINDS.values())
    counts = {k: round(n * w / total) for k, (w, _, _) in KINDS.items()}
    diff = n - sum(counts.values())
    for k in sorted(counts, key=lambda k: -KINDS[k][0])[:abs(diff)]:
        counts[k] += 1 if diff > 0 else -1
    rng = random.Random(f"plan:{seed}")
    items = []
    for kind, c in counts.items():
        profs = []
        for p, share in PROFILES.items():
            profs += [p] * round(c * share)
        while len(profs) < c:
            profs.append(rng.choices(list(PROFILES), weights=list(PROFILES.values()))[0])
        profs = profs[:c]
        rng.shuffle(profs)
        items += [(kind, p) for p in profs]
    rng.shuffle(items)
    return [(i + 1, k, p) for i, (k, p) in enumerate(items)]


def smoke_ids(rows: list[tuple[int, str, str]]) -> set[int]:
    seen, out = set(), set()
    for i, k, p in rows:
        if (k, p) not in seen:
            seen.add((k, p))
            out.add(i)
    return out


# ---- one document ---------------------------------------------------------------------------------------
def _date(rng: random.Random) -> dt.date:
    return dt.date(2025, 1, 1) + dt.timedelta(days=rng.randint(0, 690))


def render(kind: str, rng: random.Random, bilingual: bool):
    """-> (holder with .img and .d.spans, structured truth)."""
    if kind in EXTRA:
        return EXTRA[kind](rng, bilingual)
    if kind in ("encounter_adult", "encounter_child"):
        c, values = (adult if kind == "encounter_adult" else child)(rng)
        return c, {"doc_type": "encounter_form", "template": "patient_encounter_form" if kind == "encounter_adult"
                   else "encounter_form_child", "hand_font": c.hand, "values": values}
    if kind in CLAIM_KINDS:
        case = make_claim(rng.randint(100, 999), rng, 0, [])
        pages = [(page, truth) for k, page, truth in case.docs if k == kind]  # the claim form has Part A and B
        if not pages:
            raise RuntimeError(f"claim without {kind}")
        page, truth = rng.choice(pages)
        return page, {"doc_type": kind, **truth}
    sc = random_scenario(rng)
    if kind == "discharge_summary":
        sc.admission = rng.choice(sorted(ADMISSIONS))
    p = make_person(rng, rng.randint(1, 999), sc)
    when = _date(rng)
    if kind == "intake":
        return intake(p, when, rng)
    if kind == "prescription":
        return prescription(p, when, rng, rng.choice(sorted(EPISODES)) if rng.random() < 0.6 else None)
    if kind == "lab_report":
        steps = rng.choice([2, 3])
        return lab_report(p, when, rng, rng.randrange(steps), steps)
    if kind == "discharge_summary":
        return discharge(p, when, rng)
    raise KeyError(kind)


def marks(kind: str, profile: str, holder, rng: random.Random) -> tuple[list[str], list[str]]:
    """Things people add to paper. Returns (marks applied, stamp text to ignore when scoring)."""
    done, ignore = [], []
    spans = holder.d.spans
    if kind in SIGNED and rng.random() < 0.4 and capture.signature(holder.img, spans, rng):
        done.append("signature")
    if kind in STAMPED and rng.random() < 0.25:
        words = list(rng.choice(STAMP_WORDS))
        if words == ["PAID"] or words == ["RECEIVED"]:
            words.append(f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/2026")
        ignore.append(capture.stamp(holder.img, spans, rng, words))
        done.append("stamp")
    if kind in ANNOTATED and rng.random() < 0.15 and capture.pen_note(holder, spans, rng):
        done.append("pen_note")
    if kind not in ("insurance_ecard", "thermal_receipt") and rng.random() < 0.08 and capture.highlight(holder.img, spans, rng):
        done.append("highlight")
    if profile == "fax" and rng.random() < 0.7 and capture.fax_header(holder, spans, rng):
        done.append("fax_header")
    return done, ignore


def key_values(truth: dict, ref_norm: str) -> list[dict]:
    """Every structured value that is printed on the page as-is: what the app must be able to read."""
    out, seen = [], set()

    def walk(v, path):
        if isinstance(v, dict):
            for k, x in v.items():
                if k not in SKIP_KEYS:
                    walk(x, f"{path}.{k}" if path else k)
        elif isinstance(v, list):
            for i, x in enumerate(v):
                walk(x, f"{path}[{i}]")
        elif isinstance(v, (str, int, float)) and not isinstance(v, bool):
            s = str(v).strip()
            n = norm(s)
            if len(n) >= 3 and n not in seen and contains(ref_norm, s):
                seen.add(n)
                out.append({"key": path, "value": s})

    walk(truth, "")
    return out


def build_one(args) -> dict:
    i, kind, profile, seed, out, smoke = args
    rng = random.Random(f"{seed}:{i}:{kind}:{profile}")
    bilingual = kind in EXTRA and rng.random() < BILINGUAL_SHARE
    holder, truth = render(kind, rng, bilingual)
    applied, ignore = marks(kind, profile, holder, rng)
    ignore += getattr(holder, "ignore", [])  # printed text left out of the transcription (rotated side labels)
    page_w, page_h = holder.img.size
    # only text that is on the paper (a guard; generators keep inside the page)
    on_page = [sp for sp in holder.d.spans
               if 0 <= (sp["bbox"][0] + sp["bbox"][2]) / 2 <= page_w and 0 <= (sp["bbox"][1] + sp["bbox"][3]) / 2 <= page_h]
    ls = to_lines(on_page)
    text = reading_text(ls)
    img, M, meta, fmt, q = capture.apply(profile, holder.img, rng)
    W, H = img.size
    lines, cut = [], []
    for ln in ls:
        quad = capture.transform_box(M, ln["bbox"])
        cx, cy = sum(x for x, _ in quad) / 4, sum(y for _, y in quad) / 4
        if not (0 <= cx < W and 0 <= cy < H):  # cut off by rotation / perspective: not on the image
            cut.append(ln)
            continue
        inside = all(-2 <= x <= W + 2 and -2 <= y <= H + 2 for x, y in quad)
        lines.append({"text": ln["text"], "hand": ln["hand"], "quad": quad, **({} if inside else {"clipped": True})})
    if cut:
        ls = [ln for ln in ls if ln not in cut]
        text = reading_text(ls)
    boxes = [{"group": b["group"], "option": b["option"], "checked": b["checked"],
              "quad": capture.transform_box(M, b["bbox"])} for b in getattr(holder, "boxes", [])]
    sid = f"{i:04d}_{kind}"
    name = f"{sid}.{fmt}"
    if fmt == "jpg":
        img.save(out / "images" / name, quality=q)
    else:
        img.save(out / "images" / name, optimize=True)
    hand_font = getattr(holder, "hand", "oblique") if any(l["hand"] and any(l["hand"]) for l in ls) else None
    n_words = sum(len(l["hand"]) for l in ls)
    n_hand = sum(sum(l["hand"]) for l in ls)
    rec = {"id": sid, "file": f"images/{name}", "kind": kind, "app_doc_type": KINDS[kind][1],
           "app_supported": KINDS[kind][2], "capture": profile, "capture_meta": meta, "format": fmt, "jpeg_quality": q,
           "width": W, "height": H, "page_size": [page_w, page_h], "matrix": [[round(v, 6) for v in r] for r in M.tolist()],
           "bilingual": bilingual, "hand_font": hand_font, "marks": applied, "ignore_text": ignore,
           "text": text, "lines": lines, "key_values": key_values(truth, norm(text)),
           "checkboxes": boxes, "document": truth}
    (out / "truth" / f"{sid}.json").write_text(json.dumps(rec, ensure_ascii=False, default=str), encoding="utf-8")
    return {"id": sid, "file": rec["file"], "kind": kind, "app_doc_type": rec["app_doc_type"],
            "app_supported": rec["app_supported"], "capture": profile, "format": fmt, "width": W, "height": H,
            "bilingual": bilingual, "hand_font": hand_font or "", "hand_share": round(n_hand / max(1, n_words), 3),
            "lines": len(lines), "words": n_words, "key_values": len(rec["key_values"]), "marks": "+".join(applied),
            "smoke": smoke, "bytes": (out / "images" / name).stat().st_size}


# ---- dataset card -----------------------------------------------------------------------------------------
def card(rows: list[dict], args) -> str:
    by_kind = Counter(r["kind"] for r in rows)
    by_cap = Counter(r["capture"] for r in rows)
    size = sum(r["bytes"] for r in rows)
    hand = Counter(r["hand_font"] for r in rows if r["hand_font"])
    lines = [
        "# MediScan OCR benchmark set", "",
        f"{len(rows)} synthetic page images ({size / 1e9:.2f} GB), seed {args.seed}, generated {dt.date.today()} by",
        f"`python -m mediscan.synth.ocrbench --out {args.out.as_posix()} --n {args.n} --seed {args.seed}`.",
        "Every person and organisation is fictional; every page except the two encounter-form templates (which copy",
        "the original dataset's layout) carries a 'SYNTHETIC SAMPLE' line.", "",
        "Use it to (1) upload every kind of paper into the app and check nothing breaks, and (2) compare OCR engines:",
        "`python eval/ocr_bench.py run --engine paddle` / `--engine unlimited`, then `python eval/ocr_bench.py score`.",
        "See docs/OCR_BENCHMARK.md.", "",
        "## Document kinds", "", "| kind | images | app document type | app parses it |", "|---|---|---|---|"]
    for k, (_, t, sup) in KINDS.items():
        lines.append(f"| {k} | {by_kind[k]} | {t} | {'yes' if sup else 'no (must upload cleanly)'} |")
    lines += ["", "## Capture", "", "| capture | images | what it simulates |", "|---|---|---|"]
    what = {"digital": "exported PDF/PNG from hospital software", "flatbed": "office scanner, 150-300 dpi, slight skew",
            "phone": "photo on a table: perspective, background, uneven light, shadows, blur",
            "scan_app": "phone scanner app: flattened, contrast-boosted, sharpened",
            "photocopy": "greyscale copy: dark mid-tones, toner specks, edge band, streaks",
            "fax": "~100 dpi black-and-white, dropped lines (1-bit PNG)",
            "low_quality": "forwarded on WhatsApp: 800-1280 px, blurred, JPEG q35-55 twice",
            "damaged": "folds, coffee stains, faded ink, crumpling, punch holes",
            "rotated": "page turned 90/180/270 degrees"}
    for p in PROFILES:
        lines.append(f"| {p} | {by_cap[p]} | {what[p]} |")
    lines += ["", "## Other variation", "",
              f"- Handwriting fonts: {', '.join(f'{k} ({v})' for k, v in hand.most_common())}",
              f"- Bilingual Hindi + English letterheads and labels: {sum(r['bilingual'] for r in rows)} images",
              "- Pen and stamp marks: " + ", ".join(f"{k} ({v})" for k, v in Counter(
                  m for r in rows for m in r["marks"].split("+") if m).most_common()),
              "- Formats: " + ", ".join(f"{k} ({v})" for k, v in Counter(r["format"] for r in rows).most_common()),
              f"- Smoke subset (one image per kind x capture): {sum(r['smoke'] for r in rows)} images (`smoke` column)",
              "", "## Truth files", "",
              "`truth/<id>.json`: `text` (reading order), `lines` (`text`, `quad` = 4 corners in the image, `hand` = "
              "per-word 1 if handwritten), `key_values` (structured values printed on the page), `document` (the "
              "generator's structured record), `checkboxes`, `ignore_text` (stamp text, optional when scoring), "
              "`capture`, `capture_meta`, `matrix` (page -> image homography)."]
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=Path("data/ocr_bench"))
    ap.add_argument("--n", type=int, default=4000)
    ap.add_argument("--seed", type=int, default=36)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--only-smoke", action="store_true", help="build only the stratified smoke subset")
    ap.add_argument("--force", action="store_true", help="delete an existing output folder first")
    args = ap.parse_args()
    if args.out.exists() and any(args.out.iterdir()):
        if not args.force:
            sys.exit(f"{args.out} is not empty; pass --force to rebuild it")
        shutil.rmtree(args.out)
    (args.out / "images").mkdir(parents=True)
    (args.out / "truth").mkdir()
    free = shutil.disk_usage(args.out).free
    need = args.n * 330_000
    if free < need * 1.2:
        print(f"warning: {free / 1e9:.1f} GB free, the set needs about {need / 1e9:.1f} GB", file=sys.stderr)
    rows_plan = plan(args.n, args.seed)
    smoke = smoke_ids(rows_plan)
    if args.only_smoke:
        rows_plan = [r for r in rows_plan if r[0] in smoke]
    jobs = [(i, k, p, args.seed, args.out, i in smoke) for i, k, p in rows_plan]
    t0 = time.time()
    rows = []
    with Pool(args.workers) as pool:
        for j, row in enumerate(pool.imap_unordered(build_one, jobs, chunksize=4), 1):
            rows.append(row)
            if j % 100 == 0 or j == len(jobs):
                print(f"{j}/{len(jobs)}  {time.time() - t0:.0f}s", flush=True)
    rows.sort(key=lambda r: r["id"])
    with (args.out / "manifest.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    with (args.out / "manifest.jsonl").open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    (args.out / "README.md").write_text(card(rows, args), encoding="utf-8")
    print(f"done: {len(rows)} images, {sum(r['bytes'] for r in rows) / 1e9:.2f} GB, {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
