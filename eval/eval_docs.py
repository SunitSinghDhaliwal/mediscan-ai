"""Accuracy on printed documents (claims set + clinical set) against generator truth.

    python eval/eval_docs.py --claims 10 --patients 5 [--cache ocr_cache/unlimited]
"""
import argparse
import glob
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mediscan.extract.engine import Engine  # noqa: E402

D = lambda iso: "/".join(reversed(iso.split("-"))) if iso else iso  # noqa: E731
words = lambda s: " ".join(sorted(str(s or "").lower().split()))  # noqa: E731


def checks(kind: str, t: dict, r) -> dict[str, tuple]:
    f = {k: v.get("value") for k, v in r.fields.items()}
    c = {}
    if kind == "hospital_bill":
        c = {"bill_no": (t["bill_no"], f.get("bill_no")), "patient_name": (t["patient_name"], f.get("patient_name")),
             "admission_date": (D(t["admission_date"]), f.get("admission_date")),
             "gross_total": (float(t["stated_total"]), f.get("gross_total")),
             "items_count": (len(t["items"]), len(r.tables.get("items", []))),
             "items_total": (float(t["items_total"]), f.get("items_total"))}
    elif kind == "claim_form":  # IRDAI form: Part A (insured) or Part B (hospital) page; or the older one-page form
        c = {k: (t[k], f.get(k)) for k in ("policy_no", "diagnosis", "icd10") if t.get(k)}
        # the boxes hold the surname first: compare the words, not their order
        c["patient_name"] = (words(t["patient_name"]), words(f.get("patient_name")))
        c["claimed_amount"] = (float(t["claimed_amount"]), f.get("claimed_amount"))
        c["admission_date"] = (D(t["admission_date"]), f.get("admission_date"))
        if t.get("billed_amount") is not None:
            c["billed_amount"] = (float(t["billed_amount"]), f.get("billed_amount"))
    elif kind == "policy_schedule":
        c = {"policy_no": (t["policy_no"], f.get("policy_no")), "sum_insured": (float(t["sum_insured"]), f.get("sum_insured")),
             "inception": (D(t["inception"]), f.get("inception")), "room_rent": (t["room_rent"], f.get("room_rent")),
             "copay": (t["copay_pct"], f.get("copay")), "period_end": (D(t["policy_end"]), f.get("period_end"))}
    elif kind == "payment_receipt":
        c = {"amount": (float(t["amount"]), f.get("amount")), "bill_no": (t["bill_no"], f.get("bill_no"))}
    elif kind == "discharge_summary":
        c = {"patient_name": (t["patient_name"], f.get("patient_name")), "uhid": (t["uhid"], f.get("uhid")),
             "discharge_date": (D(t["discharge_date"]), f.get("discharge_date")),
             "primary_diagnosis": (t["diagnoses"][0]["description"], f.get("primary_diagnosis")),
             "medications": (sorted(m["name"] for m in t["medications"]),
                             sorted(m["name"] for m in r.tables.get("medications", [])))}
    elif kind == "lab_report":
        got = {x["test"]: x["value"] for x in r.tables.get("results", [])}
        c = {"patient_name": (t["patient_name"], f.get("patient_name"))}
        for x in t["results"]:
            c[f"result:{x['test']}"] = (x["value"], got.get(x["test"]))
    elif kind == "prescription":
        c = {"patient_name": (t["patient_name"], f.get("patient_name")), "date": (D(t["date"]), f.get("date")),
             "medications": (sorted(m["name"] for m in t["medications"]),
                             sorted(m["name"] for m in r.tables.get("medications", [])))}
    return c


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--claims", type=int, default=10)
    ap.add_argument("--patients", type=int, default=0)
    ap.add_argument("--cache", type=Path)
    ap.add_argument("--engine", default="tesseract")
    args = ap.parse_args()
    eng = Engine(ocr=args.engine, cache_dir=args.cache)
    stats = defaultdict(lambda: [0, 0])
    cls = [0, 0]
    misses = []
    items = []
    for cdir in sorted(glob.glob("data/synthetic/claims/C*"))[: args.claims]:
        truth = json.loads(Path(cdir, "truth.json").read_text())
        for d in truth["documents"]:
            items.append((Path(cdir, d["file"]), d["kind"], d["truth"]))
    for p in sorted(glob.glob("data/synthetic/clinical/truth/*.json")):
        pid = Path(p).stem.split("_")[0]
        if int(pid[1:]) <= args.patients:
            t = json.loads(Path(p).read_text())
            items.append((Path("data/synthetic/clinical", Path(p).stem + ".jpg"), t["doc_type"], t))
    for path, kind, t in items:
        r = eng.process(path.read_bytes(), path.name)
        cls[0] += 1
        cls[1] += r.doc_type == kind
        for k, (want, got) in checks(kind, t, r).items():
            ok = want == got or (isinstance(want, str) and isinstance(got, str) and want.strip().lower() == got.strip().lower())
            key = f"{kind}:{k.split(':')[0]}"
            stats[key][0] += 1
            stats[key][1] += ok
            if not ok:
                misses.append(f"{path.name} {k}: want {want!r} got {got!r}")
    tot = sum(v[0] for v in stats.values()), sum(v[1] for v in stats.values())
    print(f"engine {eng.ocr}  documents {cls[0]}  type detection {cls[1] / cls[0]:.1%}  key fields {tot[1] / tot[0]:.1%}")
    for k, (n, ok) in sorted(stats.items()):
        print(f"  {k:<36} {ok}/{n}")
    print("\n".join(misses[:40]))
    out = Path("eval/results")
    out.mkdir(parents=True, exist_ok=True)
    (out / f"docs_{args.engine if not args.cache else 'unlimited'}.json").write_text(json.dumps(
        {"documents": cls[0], "type_detection": cls[1] / cls[0], "key_fields": tot[1] / tot[0],
         "fields": {k: {"n": n, "ok": ok} for k, (n, ok) in stats.items()}, "misses": misses}, indent=1))


if __name__ == "__main__":
    main()
