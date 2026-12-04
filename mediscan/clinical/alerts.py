"""Clinical decision support: allergy conflicts, drug-drug interactions, abnormal vitals and labs, lab
trends and missing data. Input is the patient's structured record; output is a list of alerts, each with
a severity and the evidence it rests on. Decision support only - every alert says why it fired."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from ..synth.catalog import ALLERGENS, MEDS
from . import ddinter

# Curated interactions (generic pairs). DDInter covers most pairs; these are the clinically important ones
# its public download misses (both drugs in the cardiovascular ATC group) plus common Indian OPD pairs.
INTERACTIONS = {
    frozenset({"clopidogrel", "omeprazole"}): ("major", "Omeprazole blocks CYP2C19 activation of clopidogrel - reduced antiplatelet effect. Prefer pantoprazole."),
    frozenset({"warfarin", "aspirin"}): ("major", "Additive bleeding risk with warfarin and aspirin."),
    frozenset({"warfarin", "ibuprofen"}): ("major", "NSAID with warfarin raises bleeding risk."),
    frozenset({"warfarin", "clarithromycin"}): ("major", "Clarithromycin raises warfarin levels - INR may rise."),
    frozenset({"telmisartan", "spironolactone"}): ("major", "ARB + potassium-sparing diuretic - risk of hyperkalaemia. Monitor potassium."),
    frozenset({"atorvastatin", "clarithromycin"}): ("major", "Clarithromycin (CYP3A4 inhibitor) raises statin levels - myopathy risk."),
    frozenset({"aspirin", "ibuprofen"}): ("moderate", "Ibuprofen can blunt aspirin's antiplatelet effect; GI bleeding risk."),
    frozenset({"clopidogrel", "aspirin"}): ("moderate", "Dual antiplatelet therapy - intended after stenting, but bleeding risk; check duration."),
    frozenset({"metformin", "furosemide"}): ("minor", "Furosemide may raise metformin levels."),
    frozenset({"glimepiride", "clarithromycin"}): ("moderate", "Clarithromycin can cause hypoglycaemia with sulfonylureas."),
    frozenset({"levothyroxine", "calcium carbonate"}): ("moderate", "Calcium reduces levothyroxine absorption - separate by 4 hours."),
    frozenset({"spironolactone", "potassium"}): ("major", "Hyperkalaemia risk."),
    frozenset({"atorvastatin", "azithromycin"}): ("minor", "Rare reports of myopathy."),
}

VITAL_RULES = [  # key, test, severity, message
    ("bp", lambda s, d: s >= 180 or d >= 110, "critical", "Hypertensive crisis range"),
    ("bp", lambda s, d: s >= 140 or d >= 90, "moderate", "Raised blood pressure"),
    ("bp", lambda s, d: s < 90, "major", "Low blood pressure"),
]
NUM_RULES = {
    "sao2": [(lambda v: v < 90, "critical", "Oxygen saturation below 90%"), (lambda v: v < 94, "moderate", "Low oxygen saturation")],
    "spo2": [(lambda v: v < 90, "critical", "Oxygen saturation below 90%"), (lambda v: v < 94, "moderate", "Low oxygen saturation")],
    "pulse": [(lambda v: v > 130 or v < 45, "major", "Pulse rate out of safe range"), (lambda v: v > 100, "moderate", "Tachycardia")],
    "temp": [(lambda v: v >= 39, "major", "High fever"), (lambda v: v >= 38, "moderate", "Fever")],  # Celsius
    "glucose": [(lambda v: v > 300 or v < 60, "critical", "Dangerous blood glucose"), (lambda v: v > 200, "moderate", "High blood glucose")],
    "gcs": [(lambda v: v <= 8, "critical", "GCS 8 or below - airway risk"), (lambda v: v < 13, "major", "Reduced consciousness (GCS)")],
    "rr": [(lambda v: v > 28 or v < 8, "major", "Abnormal respiratory rate")],
}
CRITICAL_LABS = {"Serum Potassium": (3.0, 5.5), "Serum Sodium": (125, 155), "Serum Creatinine": (None, 2.0),
                 "Platelet Count": (1.0, None), "Haemoglobin": (8.0, None), "Fasting Blood Sugar": (60, 250),
                 "HbA1c": (None, 9.0)}
SEVERITY_ORDER = {"critical": 0, "major": 1, "moderate": 2, "minor": 3, "info": 4}


@dataclass
class Alert:
    kind: str  # allergy | interaction | vital | lab | trend | missing
    severity: str
    title: str
    detail: str
    evidence: list[dict]

    def to_json(self) -> dict:
        return asdict(self)


def generics_of(med: dict) -> set[str]:
    g = med.get("generic")
    if not g:
        m = MEDS.get(med.get("brand") or "") or next((x for x in MEDS.values() if x.brand.lower() in (med.get("name") or "").lower()), None)
        g = m.generic if m else (med.get("name") or "").lower()
    return {x.strip().lower() for x in g.split("+")}


def classes_of(med: dict) -> set[str]:
    m = MEDS.get(med.get("brand") or "") or next((x for x in MEDS.values() if x.brand.lower() in (med.get("name") or "").lower()), None)
    return set(m.classes) if m else set()


def allergy_alerts(allergies: list[dict], meds: list[dict]) -> list[Alert]:
    out = []
    for a in allergies:
        sub = (a.get("substance") or "").strip()
        key = next((k for k in ALLERGENS if k.lower() in sub.lower() or sub.lower() in k.lower()), None)
        classes = set(ALLERGENS[key][0]) if key else set()
        for m in meds:
            gens = generics_of(m)
            hit = classes & classes_of(m) or ({sub.lower()} & gens)
            if hit:
                out.append(Alert("allergy", "critical", f"{sub} allergy vs {m.get('name')}",
                                 f"Patient is allergic to {sub}; {m.get('name')} ({', '.join(sorted(gens))}) belongs to the same "
                                 f"drug class ({', '.join(sorted(hit))}). Stop or replace before dispensing.",
                                 [{"type": "allergy", "id": a.get("id"), "document_id": a.get("document_id")},
                                  {"type": "medication", "id": m.get("id"), "document_id": m.get("document_id")}]))
    return out


def interaction_alerts(meds: list[dict]) -> list[Alert]:
    """Curated pairs first (they carry a written explanation); then DDInter's major and moderate pairs when its
    CSVs have been downloaded (see ddinter.py)."""
    out, seen = [], set()
    for i, a in enumerate(meds):
        for b in meds[i + 1:]:
            for ga in generics_of(a):
                for gb in generics_of(b):
                    key = frozenset({ga, gb})
                    if key in seen or ga == gb:
                        continue
                    if key in INTERACTIONS:
                        sev, why = INTERACTIONS[key]
                    elif level := ddinter.lookup(ga, gb):
                        sev, why = level, (f"DDInter lists {ga} with {gb} as a {level} interaction. "
                                           "Check the combination is intended and monitor.")
                    else:
                        continue
                    seen.add(key)
                    out.append(Alert("interaction", sev, f"{a.get('name')} + {b.get('name')}", why,
                                         [{"type": "medication", "id": a.get("id"), "document_id": a.get("document_id")},
                                          {"type": "medication", "id": b.get("id"), "document_id": b.get("document_id")}]))
    return out


def _num(v) -> float | None:
    m = re.search(r"\d+(?:\.\d+)?", str(v or ""))
    return float(m.group(0)) if m else None


def vital_alerts(vitals: list[dict]) -> list[Alert]:
    """vitals: [{name, value, document_id, taken_on}]"""
    out = []
    for v in vitals:
        name, val = v["name"].lower(), str(v.get("value") or "")
        if name == "bp":
            m = re.match(r"(\d{2,3})/(\d{2,3})", val)
            if not m:
                continue
            s, d = int(m.group(1)), int(m.group(2))
            for _, test, sev, msg in VITAL_RULES:
                if test(s, d):
                    out.append(Alert("vital", sev, f"BP {val}", msg, [{"type": "vital", "document_id": v.get("document_id")}]))
                    break
            continue
        x = _num(val)
        if x is None:
            continue
        if name == "temp" and x > 45:  # Fahrenheit on Indian prescriptions
            x = (x - 32) * 5 / 9
        for test, sev, msg in NUM_RULES.get(name, []):
            if test(x):
                out.append(Alert("vital", sev, f"{v['name'].upper() if len(name) < 5 else v['name'].title()} {val}", msg,
                                 [{"type": "vital", "document_id": v.get("document_id")}]))
                break
    return out


def lab_alerts(labs: list[dict]) -> list[Alert]:
    """labs: [{test, value_num, unit, flag, collected_on, document_id}] - newest result per test is judged,
    and a series of 3+ results moving the wrong way raises a trend alert."""
    out = []
    by_test: dict[str, list[dict]] = {}
    for l in labs:
        by_test.setdefault(l["test"], []).append(l)
    for test, rows in by_test.items():
        rows.sort(key=lambda r: r.get("collected_on") or "")
        last = rows[-1]
        v = last.get("value_num")
        if v is None:
            continue
        lo, hi = CRITICAL_LABS.get(test, (None, None))
        if (lo is not None and v < lo) or (hi is not None and v > hi):
            out.append(Alert("lab", "critical", f"{test} {v:g} {last.get('unit') or ''}".strip(),
                             f"Outside the critical limit ({'<' + str(lo) if lo is not None else ''}{' / ' if lo and hi else ''}{'>' + str(hi) if hi is not None else ''}).",
                             [{"type": "lab", "id": last.get("id"), "document_id": last.get("document_id")}]))
        elif last.get("flag") in ("H", "L"):
            out.append(Alert("lab", "moderate", f"{test} {v:g} {last.get('unit') or ''}".strip(),
                             f"{'Above' if last['flag'] == 'H' else 'Below'} reference range {last.get('ref_range') or ''}.",
                             [{"type": "lab", "id": last.get("id"), "document_id": last.get("document_id")}]))
        vals = [r["value_num"] for r in rows if r.get("value_num") is not None]
        if len(vals) >= 3 and (all(b > a for a, b in zip(vals, vals[1:])) and last.get("flag") == "H"):
            out.append(Alert("trend", "major", f"{test} rising", f"{' -> '.join(f'{x:g}' for x in vals)} over {len(vals)} reports.",
                             [{"type": "lab", "id": r.get("id"), "document_id": r.get("document_id")} for r in rows]))
    return out


def missing_alerts(patient: dict, has_allergy_record: bool, documents: list[dict]) -> list[Alert]:
    out = []
    for key, label in (("dob", "Date of birth"), ("phone", "Phone number")):
        if not patient.get(key):
            out.append(Alert("missing", "info", f"{label} missing", f"No {label.lower()} on any reviewed document.", []))
    if not has_allergy_record:
        out.append(Alert("missing", "moderate", "Allergy status unknown",
                         "No document records allergies (or 'no known allergies'). Ask before prescribing.", []))
    for d in documents:
        for k in d.get("blank_fields", []):
            out.append(Alert("missing", "info", f"{k.replace('_', ' ').capitalize()} left blank",
                             f"Blank on {d.get('title', 'a document')}.", [{"type": "document", "document_id": d.get("id")}]))
    return out


def run_all(patient: dict, meds: list[dict], allergies: list[dict], labs: list[dict], vitals: list[dict],
            documents: list[dict], allergy_recorded: bool) -> list[dict]:
    active = [m for m in meds if m.get("active", True)]
    alerts = (allergy_alerts(allergies, active) + interaction_alerts(active) + lab_alerts(labs)
              + vital_alerts(vitals) + missing_alerts(patient, allergy_recorded, documents))
    alerts.sort(key=lambda a: SEVERITY_ORDER.get(a.severity, 9))
    return [a.to_json() for a in alerts]
