"""Generate synthetic Indian EMR documents (scan-like PNGs) with ground-truth JSON.

    python scripts/gen_synthetic.py                       # 10 scripted patients -> samples/synthetic/
    python scripts/gen_synthetic.py --patients 25 --seed 3 --clean

Per patient: 1 intake form, 2 prescriptions, 2-3 lab reports, sometimes a discharge summary.
The first 10 patients follow hand-written scenarios that guarantee every alert type occurs
(drug-allergy, drug-drug, abnormal lab, missing data); the rest are random.
Output: <out>/<PID>_<type>_<n>.png, <out>/truth/<same name>.json, <out>/manifest.json
Only needs Pillow.
"""
import argparse
import datetime as dt
import json
import random
from pathlib import Path

from synth.catalog import ABNORMAL, ADMISSIONS, ALLERGENS, CONDITIONS, EPISODES, SCENARIOS, Scenario
from synth.docs import discharge, intake, lab_report, make_person, prescription

ROOT = Path(__file__).resolve().parents[1]


def random_scenario(rng: random.Random) -> Scenario:
    conditions = rng.sample(sorted(CONDITIONS), rng.choice([0, 1, 1, 2]))
    allergies = [rng.choice(sorted(ALLERGENS))] if rng.random() < 0.3 else []
    admission = rng.choice(["pneumonia", "dengue"]) if rng.random() < 0.3 else None
    return Scenario(conditions, allergies, [rng.choice(sorted(EPISODES))], admission)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--patients", type=int, default=len(SCENARIOS))
    ap.add_argument("--seed", type=int, default=36)
    ap.add_argument("--out", type=Path, default=ROOT / "samples" / "synthetic")
    ap.add_argument("--clean", action="store_true", help="skip the scanner effect (skew, noise, blur)")
    args = ap.parse_args()

    rng = random.Random(args.seed)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "truth").mkdir(exist_ok=True)
    manifest = {"seed": args.seed, "generated": dt.date.today().isoformat(), "patients": []}

    for i in range(args.patients):
        scenario = SCENARIOS[i] if i < len(SCENARIOS) else random_scenario(rng)
        p = make_person(rng, i + 1, scenario)
        base = dt.date(2025, 10, 1) + dt.timedelta(days=rng.randint(0, 150))
        lab_steps = 3 if any(c in ABNORMAL for c in scenario.conditions) else 2
        docs = [("intake_1", intake(p, base, rng)),
                ("lab_report_1", lab_report(p, base - dt.timedelta(days=2), rng, 0, lab_steps)),
                ("prescription_1", prescription(p, base, rng, None)),
                ("lab_report_2", lab_report(p, base + dt.timedelta(days=88), rng, 1, lab_steps)),
                ("prescription_2", prescription(p, base + dt.timedelta(days=90), rng, scenario.episodes[0]))]
        if scenario.admission:
            docs.append(("discharge_summary_1", discharge(p, base + dt.timedelta(days=140), rng)))
        if lab_steps == 3:
            docs.append(("lab_report_3", lab_report(p, base + dt.timedelta(days=180), rng, 2, lab_steps)))

        files = []
        for suffix, (page, truth) in docs:
            stem = f"{p.pid}_{suffix}"
            page.save(args.out / f"{stem}.png", rng, scan=not args.clean)
            truth["patient_ref"] = p.pid
            (args.out / "truth" / f"{stem}.json").write_text(json.dumps(truth, indent=2), encoding="utf-8")
            files.append(f"{stem}.png")
        manifest["patients"].append({
            "pid": p.pid, "name": p.name, "sex": p.sex, "dob": p.dob.isoformat(),
            "conditions": [CONDITIONS[c].name for c in scenario.conditions], "allergies": scenario.allergies,
            "admission": ADMISSIONS[scenario.admission]["diagnosis"] if scenario.admission else None,
            "blank_intake_fields": p.blanks, "expected_alerts": scenario.expected_alerts, "documents": files,
        })
        print(f"{p.pid} {p.name:<22} {len(files)} documents")

    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    total = sum(len(x["documents"]) for x in manifest["patients"])
    print(f"wrote {total} documents to {args.out}")


if __name__ == "__main__":
    main()
