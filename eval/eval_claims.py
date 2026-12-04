"""How well the claim checker catches the problems planted in the synthetic claims.

    python eval/eval_claims.py --data data/synthetic/claims [--engine tesseract|truth] [--cache ocr_cache/unlimited]

--engine truth feeds the generator's ground truth straight into the checker (tests the rules alone);
otherwise every document goes through OCR + extraction first (tests the whole pipeline).
"""
import argparse
import glob
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mediscan.extract.engine import Engine  # noqa: E402
from mediscan.insurance.checker import check_claim  # noqa: E402

DETECTS = {"missing_document": lambda ids: any(i.startswith("doc_") and i not in ("doc_lab_report", "doc_prescription") for i in ids),
           "name_mismatch": lambda ids: "name_match" in ids, "date_outside_window": lambda ids: "window" in ids,
           "bill_total_mismatch": lambda ids: "bill_maths" in ids, "claimed_exceeds_billed": lambda ids: "claimed_vs_billed" in ids,
           "room_rent_over_cap": lambda ids: "room_rent" in ids, "waiting_period": lambda ids: "specific_waiting" in ids,
           "policy_inactive": lambda ids: "policy_active" in ids, "diagnosis_mismatch": lambda ids: "diagnosis_match" in ids,
           "duplicate_bill": lambda ids: "duplicate_bill" in ids, "unsupported_drug": lambda ids: "drugs_supported" in ids,
           # not planted by today's generator, but present in two demo claims made by an earlier version
           # (policy younger than 36 months, admitted for a declared pre-existing disease)
           "ped_waiting": lambda ids: "ped_waiting" in ids}
IGNORE = {"non_payable", "doc_lab_report", "doc_prescription", "extraction"}  # informational, expected on clean claims


def D(iso: str) -> str:
    return "/".join(reversed(iso.split("-")))


def truth_doc(d: dict) -> dict:
    """Convert a generator truth record into the extractor's output shape."""
    t, k = d["truth"], d["kind"]
    f = {}
    put = lambda key, v: f.__setitem__(key, {"value": v, "conf": 1.0})  # noqa: E731
    tables = {}
    if k == "claim_form":  # one page of the IRDAI form (Part A or B), or the older one-page form: what it carries
        for key in ("policy_no", "patient_name", "diagnosis", "icd10", "hospital", "claimed_amount", "billed_amount"):
            if t.get(key) not in (None, ""):
                put(key, t[key])
        put("admission_date", D(t["admission_date"])); put("discharge_date", D(t["discharge_date"]))
    elif k == "policy_schedule":
        for key in ("policy_no", "insured_name", "room_rent", "insurer", "ped"):
            put(key, t[key])
        put("sum_insured", t["sum_insured"]); put("copay", t["copay_pct"])
        put("period_start", D(t["policy_start"])); put("period_end", D(t["policy_end"])); put("inception", D(t["inception"]))
    elif k == "discharge_summary":
        put("patient_name", t["patient_name"]); put("admission_date", D(t["admission_date"]))
        put("discharge_date", D(t["discharge_date"])); put("primary_diagnosis", t["diagnoses"][0]["description"])
        tables["medications"] = t["medications"]
    elif k == "hospital_bill":
        for key in ("bill_no", "patient_name"):
            put(key, t[key])
        put("admission_date", D(t["admission_date"])); put("discharge_date", D(t["discharge_date"]))
        put("gross_total", t["stated_total"]); put("advance", t["advance"])
        tables["items"] = [{"item": (f"{i['item']}"), "qty": i["qty"], "rate": i["rate"], "amount": i["amount"],
                            "maths_ok": True} for i in t["items"]]
    elif k == "payment_receipt":
        put("amount", t["amount"]); put("bill_no", t["bill_no"]); put("received_from", t["received_from"])
    elif k in ("lab_report", "prescription"):
        put("date", D(t["date"]))
        if k == "prescription":
            tables["medications"] = t["medications"]
    return {"doc_type": k, "fields": f, "tables": tables}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/synthetic/claims")
    ap.add_argument("--engine", default="tesseract")
    ap.add_argument("--cache", type=Path)
    ap.add_argument("--n", type=int, default=100)
    args = ap.parse_args()
    eng = None if args.engine == "truth" else Engine(ocr=args.engine, cache_dir=args.cache)
    tp, fn, fp = defaultdict(int), defaultdict(int), defaultdict(int)
    seen_bills: set[str] = set()
    rows = []
    for cdir in sorted(glob.glob(f"{args.data}/C*"))[: args.n]:
        truth = json.loads(Path(cdir, "truth.json").read_text())
        docs = []
        for i, d in enumerate(truth["documents"]):
            if eng is None:
                doc = truth_doc(d)
            else:
                data = Path(cdir, d["file"]).read_bytes()
                doc = eng.process(data, d["file"]).to_json()
                doc["sha256"] = hashlib.sha256(data).hexdigest()
            doc["id"] = i + 1
            docs.append(doc)
        res = check_claim(docs, other_bill_nos=seen_bills)
        bill = next((d for d in docs if d["doc_type"] == "hospital_bill"), None)
        if bill and bill["fields"].get("bill_no", {}).get("value"):
            seen_bills.add(str(bill["fields"]["bill_no"]["value"]))
        flagged = {c["id"] for c in res["checks"] if c["status"] != "pass" and c["id"] not in IGNORE}
        for p in truth["problems"]:
            (tp if DETECTS[p](flagged) else fn)[p] += 1
        explained = set()
        for p in truth["problems"]:
            explained |= {i for i in flagged if DETECTS[p]({i})}
        # knock-on flags: with a paper missing, billed medicines can't all be matched to a prescription or
        # discharge summary; a policy too young for a specific waiting period is also too young for declared PEDs
        if "missing_document" in truth["problems"] or "doc_prescription" in flagged | {c["id"] for c in res["checks"] if c["status"] != "pass"}:
            explained.add("drugs_supported")
        if "waiting_period" in truth["problems"]:
            explained.add("ped_waiting")
        if truth["problems"] == [] or True:
            for i in flagged - explained:
                fp[i] += 1
        rows.append((truth["claim_id"], truth["problems"], res["score"], res["state"], sorted(flagged - explained)))
    for r in rows:
        print(f"{r[0]} score {r[2]:>3} {r[3]:<14} planted {r[1]}  extra flags {r[4]}")
    print()
    total_tp, total_fn = sum(tp.values()), sum(fn.values())
    print(f"planted problems caught: {total_tp}/{total_tp + total_fn}")
    for p in DETECTS:
        if tp[p] + fn[p]:
            print(f"  {p:<24} {tp[p]}/{tp[p] + fn[p]}")
    print("false alarms (flag with no planted cause):", dict(fp))
    clean = [r for r in rows if not r[1]]
    print(f"clean claims scored >= 70 and not blocked: {sum(1 for r in clean if r[3] == 'ready')}/{len(clean)}")
    Path("eval/results").mkdir(parents=True, exist_ok=True)
    Path(f"eval/results/claims_{args.engine}.json").write_text(json.dumps(
        {"caught": total_tp, "planted": total_tp + total_fn, "by_problem": {p: [tp[p], tp[p] + fn[p]] for p in DETECTS},
         "false_alarms": fp, "rows": rows}, indent=1))


if __name__ == "__main__":
    main()
