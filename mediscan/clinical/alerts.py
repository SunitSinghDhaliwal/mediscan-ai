"""Clinical decision support: allergy conflicts, drug-drug interactions, abnormal vitals and labs, lab
trends, diagnostic patterns and missing data. Input is the patient's structured record; output is a list of alerts, each with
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
    kind: str  # allergy | interaction | vital | lab | trend | pattern | missing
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


# Diagnostic patterns: combinations of results that match a recognised clinical picture, with the threshold
# each rule uses (ADA 2024 for glucose/HbA1c, WHO for haemoglobin, KDIGO for creatinine, ACC/AHA and ISH
# for blood pressure, NCEP ATP III for lipids). They flag "consistent with", never diagnose, and they stay
# quiet when the record already names the condition.
PATTERNS = [
    # id, title, known-condition words, rule(latest results) -> evidence tests or None, detail
    ("diabetes", "Results in the diabetic range", ("diabet", "t2dm", "dm2"),
     lambda r: [t for t, lim in (("HbA1c", 6.5), ("Fasting Blood Sugar", 126), ("Post Prandial Blood Sugar", 200))
                if r.get(t) is not None and r[t] >= lim],
     "HbA1c >= 6.5 %, fasting glucose >= 126 mg/dL or 2-h glucose >= 200 mg/dL (ADA). Confirm with a repeat test "
     "if diabetes isn't already diagnosed."),
    ("prediabetes", "Results in the prediabetes range", ("diabet", "prediabet", "t2dm", "dm2"),
     lambda r: [t for t, lo, hi in (("HbA1c", 5.7, 6.5), ("Fasting Blood Sugar", 100, 126))
                if r.get(t) is not None and lo <= r[t] < hi],
     "HbA1c 5.7-6.4 % or fasting glucose 100-125 mg/dL (ADA). Lifestyle advice and yearly re-testing."),
    ("anaemia", "Pattern consistent with anaemia", ("anaemi", "anemi"),
     lambda r: ["Haemoglobin"] if r.get("Haemoglobin") is not None and r["Haemoglobin"] < 12.0 else None,
     "Haemoglobin below 12 g/dL (WHO threshold for adult women; 13 for men). Check indices and iron studies."),
    ("kidney", "Pattern consistent with reduced kidney function", ("kidney", "renal", "ckd", "nephr"),
     lambda r: (["Serum Creatinine"] + (["Blood Urea"] if (r.get("Blood Urea") or 0) > 40 else []))
     if r.get("Serum Creatinine") is not None and r["Serum Creatinine"] > 1.3 else None,
     "Creatinine above 1.3 mg/dL. Work out eGFR and repeat in 3 months to tell acute from chronic (KDIGO)."),
    ("lipids", "Pattern consistent with dyslipidaemia", ("lipid", "cholesterol", "hyperlip"),
     lambda r: [t for t, lim in (("LDL Cholesterol", 160), ("Total Cholesterol", 240), ("Triglycerides", 200))
                if r.get(t) is not None and r[t] >= lim] or None,
     "LDL >= 160, total cholesterol >= 240 or triglycerides >= 200 mg/dL (NCEP ATP III 'high')."),
    ("hypothyroid", "Pattern consistent with hypothyroidism", ("thyroid",),
     lambda r: ["TSH"] + (["Free T4"] if r.get("Free T4") is not None and r["Free T4"] < 0.8 else [])
     if r.get("TSH") is not None and r["TSH"] > 4.0 else None,
     "TSH above range (with low free T4 = overt, normal free T4 = subclinical)."),
    ("hyperthyroid", "Pattern consistent with hyperthyroidism", ("thyroid", "graves"),
     lambda r: ["TSH"] + (["Free T4"] if r.get("Free T4") is not None and r["Free T4"] > 1.8 else [])
     if r.get("TSH") is not None and r["TSH"] < 0.4 else None,
     "TSH below range (with high free T4 = overt)."),
    ("liver", "Pattern consistent with liver injury", ("liver", "hepat", "cirrho"),
     lambda r: [t for t, lim in (("SGPT (ALT)", 3 * 56), ("SGOT (AST)", 3 * 40), ("Total Bilirubin", 2.0))
                if r.get(t) is not None and r[t] > lim] or None,
     "ALT or AST above 3x the upper limit, or bilirubin above 2 mg/dL."),
]


def _bp(v) -> tuple[int, int] | None:
    m = re.match(r"\s*(\d{2,3})\s*/\s*(\d{2,3})", str(v or ""))
    return (int(m.group(1)), int(m.group(2))) if m else None


def pattern_alerts(labs: list[dict], vital_history: list[dict], conditions: list[str] | None = None) -> list[Alert]:
    """labs as for lab_alerts (the newest result of each test is used); vital_history: every BP reading,
    [{name, value, document_id}]; conditions: diagnoses already on the record (they silence their pattern)."""
    known = " ".join(conditions or []).lower()
    latest: dict[str, dict] = {}
    for l in sorted(labs, key=lambda r: r.get("collected_on") or ""):
        if l.get("value_num") is not None:
            latest[l["test"]] = l
    values = {t: l["value_num"] for t, l in latest.items()}
    out, fired = [], set()
    for pid, title, words, rule, detail in PATTERNS:
        if any(w in known for w in words) or (pid == "prediabetes" and "diabetes" in fired):
            continue
        hits = rule(values)
        if not hits:
            continue
        fired.add(pid)
        shown = "; ".join(f"{t} {values[t]:g} {latest[t].get('unit') or ''}".strip() for t in hits)
        out.append(Alert("pattern", "moderate" if pid != "prediabetes" else "info", title, f"{shown}. {detail}",
                         [{"type": "lab", "id": latest[t].get("id"), "document_id": latest[t].get("document_id")}
                          for t in hits]))
    # sustained high blood pressure: two or more readings >= 140/90 on different papers
    high = [v for v in vital_history if v["name"].lower() == "bp" and (bp := _bp(v.get("value")))
            and (bp[0] >= 140 or bp[1] >= 90)]
    if len({v.get("document_id") for v in high}) >= 2 and not any(w in known for w in ("hypertens", "htn")):
        out.append(Alert("pattern", "moderate", "Pattern consistent with hypertension",
                         f"Blood pressure {', '.join(str(v['value']) for v in high)} on {len(high)} readings "
                         "(>= 140/90 on two or more occasions; ISH 2020). Confirm with home or ambulatory readings.",
                         [{"type": "vital", "document_id": v.get("document_id")} for v in high]))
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
            documents: list[dict], allergy_recorded: bool, vital_history: list[dict] | None = None,
            conditions: list[str] | None = None) -> list[dict]:
    """vitals: the latest reading of each vital; vital_history: all readings (for patterns over time)."""
    active = [m for m in meds if m.get("active", True)]
    alerts = (allergy_alerts(allergies, active) + interaction_alerts(active) + lab_alerts(labs)
              + vital_alerts(vitals) + pattern_alerts(labs, vital_history or vitals, conditions)
              + missing_alerts(patient, allergy_recorded, documents))
    alerts.sort(key=lambda a: SEVERITY_ORDER.get(a.severity, 9))
    return [a.to_json() for a in alerts]
