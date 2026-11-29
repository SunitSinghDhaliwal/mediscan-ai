"""Synthetic patients and the four document types, each returned with its ground truth."""
import datetime as dt
import random
from dataclasses import dataclass, field

from .catalog import (ABNORMAL, ADMISSIONS, ALLERGENS, CITIES, CLINICS, CONDITIONS, DOCTORS, EPISODES, FEMALE_FIRST,
                      HOSPITAL, INSURERS, LAB_TESTS, LABS, LAST, MALE_FIRST, OCCUPATIONS, PANELS_FOR, PHARMACIES,
                      RELATIONS, STREETS, Order, Scenario)
from .render import Box, Page

FOOTER = "SYNTHETIC SAMPLE DOCUMENT - generated for MediScan AI testing - not a real patient record"


def d(date: dt.date) -> str:
    return date.strftime("%d/%m/%Y")


@dataclass
class Person:
    pid: str
    first: str
    last: str
    sex: str
    dob: dt.date
    phone: str
    email: str
    street: str
    city: str
    state: str
    pin: str
    occupation: str
    emergency_name: str
    emergency_phone: str
    emergency_rel: str
    insurer: str
    policy: str
    group: str
    pharmacy: tuple[str, str, str]
    smoker: bool
    alcohol: bool
    scenario: Scenario
    blanks: list[str] = field(default_factory=list)  # intake fields deliberately left empty

    @property
    def name(self) -> str:
        return f"{self.first} {self.last}"

    def age(self, on: dt.date) -> int:
        return on.year - self.dob.year - ((on.month, on.day) < (self.dob.month, self.dob.day))

    @property
    def chronic(self) -> list[Order]:
        seen, out = set(), []
        for c in self.scenario.conditions:
            for o in CONDITIONS[c].meds:
                if o.med.generic not in seen:
                    seen.add(o.med.generic)
                    out.append(o)
        return out


def _phone(rng: random.Random) -> str:
    return f"+91 {rng.choice('6789')}{rng.randint(100, 999)}{rng.randint(10, 99)} {rng.randint(10000, 99999)}"


def make_person(rng: random.Random, idx: int, scenario: Scenario) -> Person:
    sex = rng.choice(["Male", "Female"])
    first = rng.choice(MALE_FIRST if sex == "Male" else FEMALE_FIRST)
    last = rng.choice(LAST)
    city, state, pin = rng.choice(CITIES)
    young = not scenario.conditions
    dob = dt.date(rng.randint(1994, 2003) if young else rng.randint(1950, 1985), rng.randint(1, 12), rng.randint(1, 28))
    e_first = rng.choice(MALE_FIRST + FEMALE_FIRST)
    ph_name = rng.choice(PHARMACIES)
    blanks = [f for f in ("emergency_contact_phone", "policy_number", "email") if rng.random() < 0.2]
    return Person(
        pid=f"P{idx:03d}", first=first, last=last, sex=sex, dob=dob, phone=_phone(rng),
        email=f"{first.lower()}.{last.lower()}{rng.randint(1, 99)}@example.com",
        street=rng.choice(STREETS).format(n=rng.randint(1, 999), s=rng.randint(1, 70), p=rng.randint(1, 3)),
        city=city, state=state, pin=pin, occupation=rng.choice(OCCUPATIONS),
        emergency_name=f"{e_first} {last}", emergency_phone=_phone(rng), emergency_rel=rng.choice(RELATIONS),
        insurer=rng.choice(INSURERS), policy=f"{rng.choice(['SH', 'HE', 'IL', 'NB', 'CH', 'PMJ'])}{rng.randint(10**7, 10**8 - 1)}",
        group=f"GRP-{rng.randint(1000, 9999)}",
        pharmacy=(ph_name, _phone(rng), f"{rng.randint(1, 200)}, Main Bazaar, {city}"),
        smoker=rng.random() < 0.2, alcohol=rng.random() < 0.35, scenario=scenario, blanks=blanks,
    )


def _med_line(o: Order, with_generic: bool) -> str:
    m = o.med
    return f"{m.form} {m.brand}" + (f" ({m.generic})" if with_generic else "")


def _dose(o: Order) -> str:
    return "1 cap" if o.dose == "1 tab" and o.med.form == "Cap." else o.dose


def _order_truth(o: Order) -> dict:
    m = o.med
    return {"name": f"{m.form} {m.brand}", "brand": m.brand, "generic": m.generic, "strength": m.strength,
            "dose": _dose(o), "frequency": o.frequency, "timing": o.timing, "duration": o.duration}


# ---- intake form --------------------------------------------------------------------------------
def intake(p: Person, date: dt.date, rng: random.Random) -> tuple[Page, dict]:
    sc = p.scenario
    cond_labels = sorted({CONDITIONS[c].intake_label for c in sc.conditions if CONDITIONS[c].intake_label})
    meds = ", ".join(f"{o.med.brand}" for o in p.chronic)
    allergies = ", ".join(f"{a} ({ALLERGENS[a][1].lower()})" for a in sc.allergies)
    surgeries = "PTCA with stent 2022" if "cad" in sc.conditions else ""
    reason, duration = (("Routine check-up and follow-up of " + CONDITIONS[sc.conditions[0]].name.lower(), "6 months")
                        if sc.conditions else ("General health check-up", "1 week"))
    v = {
        "name": p.name, "dob": d(p.dob), "gender": p.sex, "address": p.street, "city": p.city, "state": p.state,
        "zip": p.pin, "email": p.email, "phone": p.phone, "preferred_contact": rng.choice(["Phone", "WhatsApp", "Email"]),
        "emergency_contact_name": p.emergency_name, "emergency_contact_phone": p.emergency_phone,
        "relationship_to_patient": p.emergency_rel, "insurance_provider": p.insurer, "policy_number": p.policy,
        "group_number": p.group, "policyholder_name": p.name, "insurance_relationship": "Self",
        "reason_for_visit": reason, "duration": duration, "treated_before": "Yes" if sc.conditions else "No",
        "conditions": cond_labels, "has_meds": "Yes" if meds else "No", "medications": meds,
        "has_allergies": "Yes" if allergies else "No", "allergies": allergies,
        "has_surgery": "Yes" if surgeries else "No", "surgeries": surgeries,
        "smoker": "Yes" if p.smoker else "No", "alcohol": "Yes" if p.alcohol else "No", "drugs": "No",
        "occupation": p.occupation, "pharmacy_name": p.pharmacy[0], "pharmacy_phone": p.pharmacy[1],
        "pharmacy_address": p.pharmacy[2], "signature": p.name, "signature_date": d(date),
    }
    for key in p.blanks:
        v[key] = ""

    def boxes(options: list[str], chosen: str | list[str]) -> list:
        chosen = chosen if isinstance(chosen, list) else [chosen]
        return [Box(o, o in chosen) for o in options]

    yn = ["Yes", "No"]
    rows = [
        ["Patient Information"],
        [f"Name: {v['name']}"],
        [f"DOB (DD/MM/YYYY): {v['dob']}", f"Age: {p.age(date)}"],
        [["Gender:", *boxes(["Male", "Female", "Other"], p.sex)]],
        [f"Address: {v['address']}", f"City: {v['city']}"],
        [f"State: {v['state']}", f"PIN Code: {v['zip']}", f"Email: {v['email']}"],
        [f"Phone: {v['phone']}", ["Preferred Contact Method:", *boxes(["Phone", "WhatsApp", "Email"], v["preferred_contact"])]],
        [f"Emergency Contact Name: {v['emergency_contact_name']}", f"Phone: {v['emergency_contact_phone']}"],
        [f"Relationship to Patient: {v['relationship_to_patient']}"],
        ["Insurance Information (if applicable)"],
        [f"Provider: {v['insurance_provider']}", f"Policy number: {v['policy_number']}"],
        [f"Group Number: {v['group_number']}", f"Policyholder Name: {v['policyholder_name']}"],
        [["Relationship to Patient:", *boxes(["Self", "Spouse", "Parent", "Other"], "Self")]],
        ["Reason for Visit"],
        [f"Primary Reason for Visit: {v['reason_for_visit']}"],
        [f"Duration: {v['duration']}", ["Have you been treated for this before?", *boxes(yn, v["treated_before"])]],
        ["Medical History"],
        ["High-risk conditions? (Check all that apply)"],
        [boxes(["Diabetes", "Hypertension", "Heart Disease", "Asthma", "Thyroid Disorder", "Kidney Disease"], cond_labels)],
        [["Are you currently taking any medications?", *boxes(yn, v["has_meds"])]],
        [f"If yes, list medications: {v['medications']}"],
        [["Do you have any allergies?", *boxes(yn, v["has_allergies"])]],
        [f"If yes, list allergies: {v['allergies']}"],
        [["Have you had any surgeries or hospitalizations?", *boxes(yn, v["has_surgery"])]],
        [f"If yes, list procedures/dates: {v['surgeries']}"],
        ["Lifestyle"],
        [["Do you smoke?", *boxes(yn, v["smoker"])], ["Alcohol use?", *boxes(yn, v["alcohol"])],
         ["Recreational drugs?", *boxes(yn, "No")]],
        [f"Occupation: {v['occupation']}"],
        ["Preferred Pharmacy"],
        [f"Pharmacy Name: {v['pharmacy_name']}", f"Phone Number: {v['pharmacy_phone']}"],
        [f"Address: {v['pharmacy_address']}"],
        ["Consent"],
        [f"Signature: {v['signature']}", f"Date: {v['signature_date']}"],
    ]
    heads = {i for i, r in enumerate(rows) if len(r) == 1 and isinstance(r[0], str) and ":" not in r[0]
             and not r[0].startswith("High-risk")}
    clinic = rng.choice(CLINICS)
    page = Page(tick_style=rng.choice(["x", "tick"]))
    page.text(clinic["name"], size=40, bold=True, align="center")
    page.text(clinic["address"] + "  |  Ph: " + clinic["phone"], size=22, align="center")
    page.gap(10)
    page.text("NEW PATIENT INTAKE FORM", size=32, bold=True, align="center")
    page.gap(10)
    page.table(rows, [0.36, 0.30, 0.34], size=23, header=False, heads=heads, hand_values=True, pad=8)
    page.footer(FOOTER)
    return page, {"doc_type": "intake", "date": date.isoformat(), "fields": v, "blank_fields": p.blanks}


# ---- prescription -------------------------------------------------------------------------------
def _vitals(p: Person, rng: random.Random) -> dict:
    htn = any(c in p.scenario.conditions for c in ("htn", "hf", "cad"))
    sys_bp = rng.randint(134, 152) if htn else rng.randint(112, 128)
    return {"bp": f"{sys_bp}/{rng.randint(82, 94) if htn else rng.randint(70, 82)}", "pulse": rng.randint(66, 96),
            "temp": rng.choice(["98.4", "98.6", "99.1", "100.2"]), "spo2": rng.randint(95, 99),
            "weight": rng.randint(52, 92)}


def prescription(p: Person, date: dt.date, rng: random.Random, episode: str | None) -> tuple[Page, dict]:
    clinic = rng.choice(CLINICS)
    doc = rng.choice(DOCTORS)
    ep = EPISODES[episode] if episode else None
    orders = list(ep.meds) if ep else []
    orders += [o for o in p.chronic if o.med.generic not in {x.med.generic for x in orders}]
    diagnoses = ([{"description": ep.diagnosis, "icd10": ep.icd10}] if ep else []) + \
                [{"description": CONDITIONS[c].name, "icd10": CONDITIONS[c].icd10} for c in p.scenario.conditions]
    complaint = ep.complaint if ep else "Routine follow-up, no fresh complaints"
    vit = _vitals(p, rng)
    with_generic = rng.random() < 0.5
    opd = f"OPD/{date.year}/{rng.randint(1000, 9999)}"
    sex = p.sex[0]

    page = Page()
    page.text(clinic["name"], size=40, bold=True, align="center")
    page.text(clinic["address"] + "  |  Ph: " + clinic["phone"], size=22, align="center")
    page.hr()
    page.pair_line(f"{doc['name']}, {doc['quals']}", f"Reg. No.: {doc['reg']}", size=24, bold=True)
    page.hr(2)
    page.pair_line(f"Patient Name: {p.name}", f"Date: {d(date)}")
    page.pair_line(f"Age/Sex: {p.age(date)} Y / {sex}", f"OPD No.: {opd}")
    page.text(f"BP: {vit['bp']} mmHg   Pulse: {vit['pulse']}/min   Temp: {vit['temp']} F   "
              f"SpO2: {vit['spo2']}%   Weight: {vit['weight']} kg", size=24)
    page.gap(8)
    page.text(f"C/O: {complaint}", size=25)
    page.text("Diagnosis: " + "; ".join(x["description"] for x in diagnoses), size=25)
    page.gap(10)
    page.text("Rx", size=44, bold=True)
    rows = [["#", "Medicine", "Dose", "Frequency", "Duration", "Instructions"]]
    for i, o in enumerate(orders, 1):
        rows.append([str(i), _med_line(o, with_generic), _dose(o), o.frequency, o.duration, o.timing])
    page.table(rows, [0.05, 0.36, 0.1, 0.13, 0.13, 0.23], size=23)
    advice = ["Plenty of oral fluids", "Low salt, low sugar diet", "Walk 30 minutes daily"]
    page.text("Advice: " + "; ".join(rng.sample(advice, 2)), size=24)
    follow = date + dt.timedelta(days=rng.choice([7, 14, 30]))
    page.text(f"Follow-up: {d(follow)}", size=24)
    page.gap(50)
    page.text(doc["name"], size=24, bold=True, align="right")
    page.text("(Signature)", size=20, align="right")
    page.footer(FOOTER)
    truth = {"doc_type": "prescription", "date": date.isoformat(), "patient_name": p.name, "age": p.age(date),
             "sex": p.sex, "doctor": doc["name"], "clinic": clinic["name"], "opd_no": opd, "vitals": vit,
             "complaint": complaint, "diagnoses": diagnoses, "medications": [_order_truth(o) for o in orders],
             "follow_up": follow.isoformat(), "generic_printed": with_generic}
    return page, truth


# ---- lab report ----------------------------------------------------------------------------------
def _lab_value(test: str, p: Person, step: int, steps: int, rng: random.Random) -> float:
    t = LAB_TESTS[test]
    for c in p.scenario.conditions:
        if test in ABNORMAL.get(c, {}):
            start, end = ABNORMAL[c][test]
            frac = step / max(1, steps - 1)
            return round(start + (end - start) * frac + rng.uniform(-0.03, 0.03) * abs(start), t.decimals)
    lo = t.low if t.low is not None else t.high * 0.55
    hi = t.high if t.high is not None else t.low * 1.6
    span = hi - lo
    return round(rng.uniform(lo + 0.2 * span, hi - 0.2 * span), t.decimals)


def lab_report(p: Person, date: dt.date, rng: random.Random, step: int, steps: int) -> tuple[Page, dict]:
    lab = rng.choice(LABS)
    panels = ["COMPLETE BLOOD COUNT"] + [x for c in p.scenario.conditions for x in PANELS_FOR.get(c, [])]
    if not p.scenario.conditions:
        panels.append("LIVER FUNCTION TEST")
    panels = list(dict.fromkeys(panels))
    lab_id = f"LB{date:%y%m}{rng.randint(10000, 99999)}"
    ref_by = rng.choice(DOCTORS)["name"]

    page = Page()
    page.text(lab["name"], size=40, bold=True, align="center")
    page.text(f"{lab['address']}  |  Ph: {lab['phone']}", size=22, align="center")
    page.text("NABL Accredited Laboratory", size=20, align="center")
    page.hr()
    page.table([[f"Patient Name: {p.name}", f"Lab ID: {lab_id}"],
                [f"Age / Sex: {p.age(date)} Y / {p.sex}", f"Collected On: {d(date)} 08:{rng.randint(10, 55)}"],
                [f"Referred By: {ref_by}", f"Reported On: {d(date)} 1{rng.randint(3, 8)}:{rng.randint(10, 55)}"]],
               [0.55, 0.45], size=23, header=False)
    results = []
    for panel in panels:
        page.text(panel, size=27, bold=True, align="center")
        rows = [["Test Name", "Result", "Flag", "Unit", "Biological Ref. Interval"]]
        for t in (t for t in LAB_TESTS.values() if t.panel == panel):
            val = _lab_value(t.name, p, step, steps, rng)
            flag = "H" if t.high is not None and val > t.high else "L" if t.low is not None and val < t.low else ""
            shown = f"{val:.{t.decimals}f}"
            rows.append([t.name, shown, flag, t.unit, t.ref_text()])
            results.append({"panel": panel, "test": t.name, "value": shown, "unit": t.unit,
                            "ref_range": t.ref_text(), "flag": flag or "N"})
        page.table(rows, [0.36, 0.14, 0.09, 0.16, 0.25], size=23)
    page.text("*** End of Report ***", size=22, align="center")
    page.gap(40)
    page.text(lab["pathologist"], size=22, bold=True, align="right")
    page.footer(FOOTER)
    truth = {"doc_type": "lab_report", "date": date.isoformat(), "patient_name": p.name, "age": p.age(date),
             "sex": p.sex, "lab": lab["name"], "lab_id": lab_id, "referred_by": ref_by, "results": results}
    return page, truth


# ---- discharge summary ---------------------------------------------------------------------------
def discharge(p: Person, admitted: dt.date, rng: random.Random) -> tuple[Page, dict]:
    a = ADMISSIONS[p.scenario.admission]
    discharged = admitted + dt.timedelta(days=a["days"])
    consultant = rng.choice(DOCTORS)
    orders = list(a["meds"])
    orders += [o for o in p.chronic if o.med.generic not in {x.med.generic for x in orders}]
    known = [CONDITIONS[c].name for c in p.scenario.conditions]
    diagnoses = [{"description": a["diagnosis"], "icd10": a["icd10"]}] + \
                [{"description": CONDITIONS[c].name, "icd10": CONDITIONS[c].icd10} for c in p.scenario.conditions]
    he_she = "male" if p.sex == "Male" else "female"
    history = (f"{p.age(admitted)} year old {he_she}, " +
               (f"a known case of {', '.join(k.lower() for k in known)}, " if known else "with no significant past history, ") +
               f"presented with {a['complaint']}.")
    allergy_text = ", ".join(p.scenario.allergies) or "No known drug allergies"
    uhid, ipd = f"CC{rng.randint(100000, 999999)}", f"IPD/{admitted.year}/{rng.randint(1000, 9999)}"

    page = Page()
    page.text(HOSPITAL["name"], size=40, bold=True, align="center")
    page.text(f"{HOSPITAL['address']}  |  Ph: {HOSPITAL['phone']}", size=22, align="center")
    page.hr()
    page.text("DISCHARGE SUMMARY", size=32, bold=True, align="center")
    page.gap(6)
    page.table([[f"Patient Name: {p.name}", f"UHID: {uhid}"],
                [f"Age / Sex: {p.age(admitted)} Y / {p.sex}", f"IPD No.: {ipd}"],
                [f"Date of Admission: {d(admitted)}", f"Date of Discharge: {d(discharged)}"],
                [f"Consultant: {consultant['name']}", "Department: Internal Medicine"]],
               [0.55, 0.45], size=23, header=False)
    page.section("Final Diagnosis:")
    for i, x in enumerate(diagnoses, 1):
        page.text(f"{i}. {x['description']}", size=25)
    page.section("History of Present Illness:")
    page.para(history)
    page.section("Known Allergies:")
    page.para(allergy_text)
    page.section("Course in Hospital:")
    page.para(a["course"])
    page.section("Procedures Done:")
    page.para(a["procedures"])
    page.section("Condition at Discharge:")
    page.para("Stable, afebrile, vitals within normal limits.")
    page.section("Discharge Medications:")
    for i, o in enumerate(orders, 1):
        m = o.med
        page.text(f"{i}. {m.form} {m.brand} - {_dose(o)} - {o.frequency} - {o.timing} - {o.duration}", size=25)
    page.section("Advice:")
    page.para("Review in medicine OPD after 7 days with CBC and KFT reports. Report immediately in case of chest pain, "
              "breathlessness, bleeding or high grade fever.")
    page.gap(30)
    page.text(f"{consultant['name']} ({consultant['quals']})", size=23, bold=True, align="right")
    page.footer(FOOTER)
    truth = {"doc_type": "discharge_summary", "date": discharged.isoformat(), "admission_date": admitted.isoformat(),
             "discharge_date": discharged.isoformat(), "patient_name": p.name, "age": p.age(admitted), "sex": p.sex,
             "uhid": uhid, "ipd_no": ipd, "consultant": consultant["name"], "diagnoses": diagnoses,
             "allergies": p.scenario.allergies, "procedures": a["procedures"],
             "medications": [_order_truth(o) for o in orders]}
    return page, truth
