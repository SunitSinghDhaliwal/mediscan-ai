"""Clinical history per patient (Ramit's generator): intake, prescriptions, lab reports, discharge summary.
The first 10 patients follow scripted scenarios so every alert type occurs; the rest are random."""
from __future__ import annotations

import datetime as dt
import json
import random
from pathlib import Path

from .catalog import ABNORMAL, ADMISSIONS, ALLERGENS, CONDITIONS, EPISODES, SCENARIOS, Scenario
from .docs import discharge, intake, lab_report, make_person, prescription


def random_scenario(rng: random.Random) -> Scenario:
    conditions = rng.sample(sorted(CONDITIONS), rng.choice([0, 1, 1, 2]))
    allergies = [rng.choice(sorted(ALLERGENS))] if rng.random() < 0.3 else []
    admission = rng.choice(["pneumonia", "dengue"]) if rng.random() < 0.3 else None
    return Scenario(conditions, allergies, [rng.choice(sorted(EPISODES))], admission)


def clinical_patients(out: Path, patients: int, seed: int, clean: bool = False) -> list[dict]:
    rng = random.Random(seed)
    out.mkdir(parents=True, exist_ok=True)
    (out / "truth").mkdir(exist_ok=True)
    rows = []
    for i in range(patients):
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
            page.save(out / f"{stem}.jpg", rng, scan=not clean)
            truth["patient_ref"] = p.pid
            (out / "truth" / f"{stem}.json").write_text(json.dumps(truth, indent=2), encoding="utf-8")
            files.append(f"{stem}.jpg")
        rows.append({"pid": p.pid, "name": p.name, "sex": p.sex, "dob": p.dob.isoformat(), "phone": p.phone,
                     "conditions": [CONDITIONS[c].name for c in scenario.conditions], "allergies": scenario.allergies,
                     "admission": ADMISSIONS[scenario.admission]["diagnosis"] if scenario.admission else None,
                     "blank_intake_fields": p.blanks, "expected_alerts": scenario.expected_alerts, "documents": files})
    return rows
