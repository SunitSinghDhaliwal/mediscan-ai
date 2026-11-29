"""Generate the MediScan synthetic dataset.

    python -m mediscan.synth.generate --out data/synthetic --forms 200 --claims 30 --patients 20

data/synthetic/
  forms/      encounter forms (adult + child), <id>.jpg + <id>.json (every field, checkbox and box)
  clinical/   patients' intake, prescriptions, lab reports, discharge summaries (+ truth/)
  claims/     C001/ ... one folder per insurance claim: documents + truth.json (incl. planted problems)
  manifest.json
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import random
from pathlib import Path

from .encounter import adult, child
from .insurance import make_claim


def gen_forms(out: Path, n: int, rng: random.Random, clean: bool) -> list[dict]:
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for i in range(n):
        kind = "patient_encounter_form" if i % 2 == 0 else "encounter_form_child"
        canvas, truth = (adult if kind == "patient_encounter_form" else child)(rng)
        fid = f"emr_{i + 1:04d}"
        if clean:
            img, angle = canvas.img, 0.0
        else:
            img, angle = canvas.scanned(rng, rng.choice([0.6, 1.0, 1.0, 1.4]))
        fields, boxes = canvas.boxes_after_rotation(angle)
        img.save(out / f"{fid}.jpg", quality=92)
        (out / f"{fid}.json").write_text(json.dumps(
            {"id": fid, "template": kind, "hand_font": canvas.hand, "tick": canvas.tick, "rotation": round(angle, 3),
             "values": truth, "fields": fields, "checkboxes": boxes}, indent=1), encoding="utf-8")
        rows.append({"id": fid, "template": kind, "hand_font": canvas.hand})
    return rows


def gen_claims(out: Path, n: int, rng: random.Random, clean: bool) -> list[dict]:
    out.mkdir(parents=True, exist_ok=True)
    prior: list[str] = []
    rows = []
    for i in range(n):
        # ~40% clean, the rest with one or two planted problems
        k = rng.choices([0, 1, 2], weights=[4, 4, 2])[0]
        case = make_claim(101 + i, rng, k, prior)
        prior.append(case.bill_no)
        folder = out / case.cid
        folder.mkdir(exist_ok=True)
        docs = []
        counts: dict[str, int] = {}
        for kind, page, truth in case.docs:
            counts[kind] = counts.get(kind, 0) + 1
            name = f"{case.cid}_{kind}{'_' + str(counts[kind]) if counts[kind] > 1 else ''}.jpg"
            page.save(folder / name, rng, scan=not clean)
            docs.append({"file": name, "kind": kind, "truth": truth})
        p = case.person
        truth = {"claim_id": case.cid, "admission": case.admission, "patient": {
            "name": p.name, "dob": p.dob.isoformat(), "sex": p.sex, "phone": p.phone, "policy_no": case.policy_no},
            "insurer": case.plan.insurer, "plan": case.plan.product, "sum_insured": case.plan.sum_insured,
            "room": case.room, "admitted": case.admitted.isoformat(), "discharged": case.discharged.isoformat(),
            "claimed": case.claimed, "billed": case.billed, "bill_no": case.bill_no,
            "problems": case.problems, "missing_document": case.missing, "documents": docs}
        (folder / "truth.json").write_text(json.dumps(truth, indent=1, default=str), encoding="utf-8")
        rows.append({"claim_id": case.cid, "problems": case.problems, "documents": len(docs)})
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=Path("data/synthetic"))
    ap.add_argument("--forms", type=int, default=200)
    ap.add_argument("--patients", type=int, default=20)
    ap.add_argument("--claims", type=int, default=30)
    ap.add_argument("--seed", type=int, default=36)
    ap.add_argument("--clean", action="store_true", help="no scanner effects")
    args = ap.parse_args()
    rng = random.Random(args.seed)
    manifest = {"seed": args.seed, "generated": dt.date.today().isoformat()}
    if args.forms:
        manifest["forms"] = gen_forms(args.out / "forms", args.forms, rng, args.clean)
        print(f"forms: {args.forms}")
    if args.patients:
        from .clinical import clinical_patients
        manifest["clinical"] = clinical_patients(args.out / "clinical", args.patients, args.seed, args.clean)
        print(f"clinical patients: {args.patients}")
    if args.claims:
        manifest["claims"] = gen_claims(args.out / "claims", args.claims, rng, args.clean)
        print(f"claims: {args.claims}")
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
