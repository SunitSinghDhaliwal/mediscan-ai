"""Synthetic insurance claim cases: policy schedule, IRDAI-style claim form (Part A + B), itemised hospital
bill and payment receipt, bundled with the patient's discharge summary, lab reports and prescriptions.

Some cases get planted problems (missing document, name mismatch, padded bill, room rent over the cap,
waiting-period breach, ...). The truth file lists them, so the claim checker's accuracy can be measured.
"""
from __future__ import annotations

import datetime as dt
import random
from dataclasses import dataclass, field

from ..insurance.rules import PLANS, ROOM_CATEGORIES, Plan
from .catalog import ADMISSIONS, CONDITIONS, HOSPITAL, MEDS, Scenario
from .docs import FOOTER, Person, d, discharge, lab_report, make_person, prescription
from .render import Box, Page

PROBLEMS = ["missing_document", "name_mismatch", "date_outside_window", "bill_total_mismatch",
            "claimed_exceeds_billed", "room_rent_over_cap", "waiting_period", "policy_inactive",
            "diagnosis_mismatch", "duplicate_bill", "unsupported_drug"]

INPATIENT_DRUGS = {  # extra drugs given in hospital and billed by the pharmacy, per admission
    "nstemi": [("Inj. Enoxaparin 60 mg", 6, 520), ("Inj. Pantoprazole 40 mg", 8, 65), ("DES Stent (Xience)", 1, 29600)],
    "adhf": [("Inj. Furosemide 20 mg", 12, 18), ("Inj. Pantoprazole 40 mg", 10, 65)],
    "pneumonia": [("Inj. Ceftriaxone 1 g", 8, 95), ("Inj. Azithromycin 500 mg", 3, 310), ("Budecort Respules", 12, 28)],
    "dengue": [("IV NS 500 ml", 10, 42), ("IV RL 500 ml", 6, 48), ("Inj. Ondansetron 4 mg", 4, 22)],
    "appendicitis": [("Inj. Ceftriaxone 1 g", 6, 95), ("Inj. Metronidazole 100 ml", 6, 38), ("Inj. Tramadol 50 mg", 4, 35)],
    "cataract": [("Foldable IOL (Acrysof)", 1, 14500), ("Viscoelastic gel", 1, 1200)],
}
INVESTIGATIONS = {
    "nstemi": [("ECG", 3, 250), ("Troponin I", 2, 1100), ("2D Echocardiography", 1, 2500), ("Coronary Angiography", 1, 15000)],
    "adhf": [("ECG", 2, 250), ("Chest X-Ray PA", 2, 450), ("2D Echocardiography", 1, 2500), ("NT-proBNP", 1, 2400)],
    "pneumonia": [("Chest X-Ray PA", 2, 450), ("Sputum Culture", 1, 900), ("Blood Culture", 1, 1100)],
    "dengue": [("NS1 Antigen", 1, 650), ("Platelet Count", 4, 150), ("Dengue IgM", 1, 700)],
    "appendicitis": [("USG Whole Abdomen", 1, 1500), ("Histopathology", 1, 1200)],
    "cataract": [("A-Scan Biometry", 1, 1500), ("Keratometry", 1, 500)],
}
LAB_PRICE = {"COMPLETE BLOOD COUNT": 350, "DIABETES PROFILE": 600, "LIPID PROFILE": 700, "KIDNEY FUNCTION TEST": 650,
             "ELECTROLYTES": 500, "LIVER FUNCTION TEST": 700, "THYROID PROFILE": 600}
PROCEDURE = {"nstemi": ("PTCA with stent - procedure charges", 95000), "appendicitis":
             ("Laparoscopic appendicectomy - surgeon + OT", 48000), "cataract": ("Phacoemulsification - surgeon + OT", 18000)}
CONSUMABLES = [("Admission kit", 750), ("Gloves (box)", 320), ("Surgical mask", 150), ("Registration charges", 500),
               ("Cotton and gauze", 240), ("Documentation charges", 300)]
MED_PRICE = 18  # per tablet, for discharge medicines


@dataclass
class ClaimCase:
    cid: str
    person: Person
    plan: Plan
    policy_no: str
    policy_start: dt.date
    policy_end: dt.date
    admitted: dt.date
    discharged: dt.date
    room: str
    problems: list[str] = field(default_factory=list)
    docs: list[tuple[str, Page, dict]] = field(default_factory=list)  # (kind, page, truth)
    claimed: int = 0
    billed: int = 0
    bill_no: str = ""


def _money(n: float) -> str:
    return f"{n:,.2f}"


def _bill_items(case: ClaimCase, adm: str, lab_truths: list[dict], meds: list[dict], rng: random.Random) -> list[dict]:
    days = max(1, (case.discharged - case.admitted).days)
    rate = ROOM_CATEGORIES[case.room]
    items = [{"head": "Room Charges", "item": f"{case.room} ({days} days x {rate})", "qty": days, "rate": rate},
             {"head": "Nursing", "item": "Nursing charges", "qty": days, "rate": 600},
             {"head": "Consultation", "item": "Consultant visits", "qty": days * 2, "rate": 800}]
    for name, qty, price in INPATIENT_DRUGS[adm]:
        items.append({"head": "Pharmacy", "item": name, "qty": qty, "rate": price})
    for m in meds[:4]:
        items.append({"head": "Pharmacy", "item": m["name"], "qty": 10, "rate": MED_PRICE})
    for name, qty, price in INVESTIGATIONS[adm]:
        items.append({"head": "Investigations", "item": name, "qty": qty, "rate": price})
    for t in lab_truths:
        for panel in dict.fromkeys(r["panel"] for r in t["results"]):
            items.append({"head": "Investigations", "item": panel.title(), "qty": 1, "rate": LAB_PRICE.get(panel, 500)})
    if adm in PROCEDURE:
        name, price = PROCEDURE[adm]
        items.append({"head": "Procedure", "item": name, "qty": 1, "rate": price})
    for name, price in rng.sample(CONSUMABLES, rng.randint(2, 4)):
        items.append({"head": "Consumables", "item": name, "qty": 1, "rate": price})
    for it in items:
        it["amount"] = it["qty"] * it["rate"]
    return items


def policy_schedule(case: ClaimCase, rng: random.Random) -> tuple[Page, dict]:
    p, plan = case.person, case.plan
    page = Page()
    page.text(f"{plan.insurer.upper()} INSURANCE COMPANY LTD.", size=38, bold=True, align="center")
    page.text("IRDAI Reg. No. 1" + str(rng.randint(10, 99)) + "  |  Toll free: 1800-" + str(rng.randint(100, 999)) + "-"
              + str(rng.randint(1000, 9999)), size=21, align="center")
    page.hr()
    page.text("POLICY SCHEDULE - HEALTH INSURANCE", size=30, bold=True, align="center")
    page.gap(8)
    rows = [[f"Policy Number: {case.policy_no}", f"Product: {plan.product}"],
            [f"Insured Name: {p.name}", f"Date of Birth: {d(p.dob)}"],
            [f"Gender: {p.sex}", f"Relationship: Self"],
            [f"Policy Period: {d(case.policy_start)} to {d(case.policy_end)}",
             f"First Inception: {d(case.inception)}"],
            [f"Sum Insured: Rs. {_money(plan.sum_insured)}", f"Co-payment: {plan.copay_pct}%"],
            [f"Room Rent Limit: {plan.room_rent}", f"TPA: {plan.tpa}"]]
    page.table(rows, [0.5, 0.5], size=24, header=False)
    page.section("Pre-existing diseases declared:")
    ped = [CONDITIONS[c].name for c in p.scenario.conditions]
    page.para(", ".join(ped) if ped else "None")
    page.section("Waiting periods:")
    page.para("Initial waiting period: 30 days (except accidents). Pre-existing diseases: 36 months. "
              "Specified diseases (cataract, hernia, gall stones, kidney stones): 24 months. "
              "Pre-hospitalisation: 30 days. Post-hospitalisation: 60 days.")
    page.section("Permanent exclusions:")
    page.para("Cosmetic or plastic surgery; alcohol or drug abuse; maternity; non-medical items as per IRDAI list.")
    page.gap(30)
    page.text("Authorised Signatory", size=22, bold=True, align="right")
    page.footer(FOOTER)
    truth = {"doc_type": "policy_schedule", "policy_no": case.policy_no, "insurer": plan.insurer,
             "product": plan.product, "insured_name": p.name, "dob": p.dob.isoformat(), "sex": p.sex,
             "policy_start": case.policy_start.isoformat(), "policy_end": case.policy_end.isoformat(),
             "inception": case.inception.isoformat(), "sum_insured": plan.sum_insured,
             "copay_pct": plan.copay_pct, "room_rent": plan.room_rent, "tpa": plan.tpa, "ped": ped}
    return page, truth


def hospital_bill(case: ClaimCase, items: list[dict], name: str, uhid: str, ipd: str, stated_total: int | None,
                  rng: random.Random) -> tuple[Page, dict]:
    total = sum(i["amount"] for i in items)
    shown_total = stated_total if stated_total is not None else total
    page = Page()
    page.text(HOSPITAL["name"], size=40, bold=True, align="center")
    page.text(f"{HOSPITAL['address']}  |  Ph: {HOSPITAL['phone']}  |  GSTIN 03AAACC{rng.randint(1000, 9999)}K1Z5",
              size=21, align="center")
    page.hr()
    page.text("FINAL BILL (IN-PATIENT)", size=32, bold=True, align="center")
    page.gap(6)
    page.table([[f"Bill No.: {case.bill_no}", f"Bill Date: {d(case.discharged)}"],
                [f"Patient Name: {name}", f"UHID: {uhid}"],
                [f"IPD No.: {ipd}", f"Room: {case.room}"],
                [f"Date of Admission: {d(case.admitted)}", f"Date of Discharge: {d(case.discharged)}"]],
               [0.55, 0.45], size=23, header=False)
    rows = [["S.No.", "Particulars", "Qty", "Rate", "Amount (Rs.)"]]
    for n, it in enumerate(items, 1):
        rows.append([str(n), f"{it['head']}: {it['item']}" if it["head"] in ("Consumables",) else it["item"],
                     str(it["qty"]), _money(it["rate"]), _money(it["amount"])])
    page.table(rows, [0.08, 0.5, 0.08, 0.16, 0.18], size=21, pad=6)
    advance = min(rng.choice([10000, 20000, 25000, 50000]), int(shown_total * 0.4) // 1000 * 1000)
    page.table([["Gross Total", _money(shown_total)], ["Less: Advance paid", _money(advance)],
                ["Balance paid at discharge", _money(shown_total - advance)]], [0.7, 0.3], size=23, header=False)
    page.gap(30)
    page.text("Billing Executive", size=22, bold=True, align="right")
    page.footer(FOOTER)
    truth = {"doc_type": "hospital_bill", "bill_no": case.bill_no, "bill_date": case.discharged.isoformat(),
             "patient_name": name, "uhid": uhid, "ipd_no": ipd, "room": case.room,
             "admission_date": case.admitted.isoformat(), "discharge_date": case.discharged.isoformat(),
             "items": items, "items_total": total, "stated_total": shown_total, "advance": advance}
    return page, truth


def payment_receipt(case: ClaimCase, amount: int, name: str, rng: random.Random) -> tuple[Page, dict]:
    rno = f"RCPT/{case.discharged.year}/{rng.randint(10000, 99999)}"
    mode = rng.choice(["UPI", "Debit Card", "Cash", "NEFT"])
    page = Page()
    page.text(HOSPITAL["name"], size=38, bold=True, align="center")
    page.text(HOSPITAL["address"], size=21, align="center")
    page.hr()
    page.text("PAYMENT RECEIPT", size=32, bold=True, align="center")
    page.gap(10)
    page.table([[f"Receipt No.: {rno}", f"Date: {d(case.discharged)}"],
                [f"Received from: {name}", f"Against Bill No.: {case.bill_no}"],
                [f"Amount: Rs. {_money(amount)}", f"Payment Mode: {mode}"]], [0.55, 0.45], size=24, header=False)
    page.text("Received with thanks towards final settlement of in-patient bill.", size=23)
    page.gap(40)
    page.text("Cashier", size=22, bold=True, align="right")
    page.footer(FOOTER)
    return page, {"doc_type": "payment_receipt", "receipt_no": rno, "date": case.discharged.isoformat(),
                  "received_from": name, "bill_no": case.bill_no, "amount": amount, "mode": mode}


def claim_form(case: ClaimCase, diagnosis: str, icd: str, ipd: str, doctor: str, procedure: str,
               rng: random.Random) -> tuple[Page, dict]:
    p = case.person
    bank = rng.choice([("State Bank of India", "SBIN0001"), ("Punjab National Bank", "PUNB0012"),
                       ("HDFC Bank", "HDFC0000"), ("ICICI Bank", "ICIC0000")])
    ifsc = f"{bank[1]}{rng.randint(100, 999)}"
    page = Page()
    page.text("CLAIM FORM - HEALTH INSURANCE POLICY", size=32, bold=True, align="center")
    page.text(f"{case.plan.insurer} / TPA: {case.plan.tpa}", size=22, align="center")
    page.hr()
    page.text("PART A - TO BE FILLED IN BY THE INSURED", size=26, bold=True)
    page.table([[f"Policy No.: {case.policy_no}", f"Company / TPA ID: {rng.randint(100000, 999999)}"],
                [f"Name of Primary Insured: {p.name}", "Relationship of patient: Self"],
                [f"Name of Patient: {p.name}", f"Gender: {p.sex}"],
                [f"Date of Birth: {d(p.dob)}", f"Mobile: {p.phone}"],
                [f"Address: {p.street}, {p.city}, {p.state} - {p.pin}"],
                [f"Name of Hospital: {HOSPITAL['name']}", "Room category: " + case.room],
                [f"Date of Admission: {d(case.admitted)}", f"Date of Discharge: {d(case.discharged)}"],
                [f"Diagnosis: {diagnosis}"],
                [["Claim type:", *[Box(o, o == "Reimbursement")
                                   for o in ("Reimbursement", "Cashless", "Pre/Post hospitalisation")]]],
                [f"Total Amount Claimed (Rs.): {_money(case.claimed)}"],
                [f"Bank Name: {bank[0]}", f"IFSC Code: {ifsc}"]],
               [0.55, 0.45], size=22, header=False, hand_values=True)
    page.text("I hereby declare that the information furnished in this claim form is true and correct.", size=21)
    page.table([[f"Signature of Insured: {p.name}", f"Date: {d(case.discharged + dt.timedelta(days=3))}"]],
               [0.6, 0.4], size=22, header=False, hand_values=True)
    page.text("PART B - TO BE FILLED IN BY THE HOSPITAL", size=26, bold=True)
    page.table([[f"Name of Hospital: {HOSPITAL['name']}", f"Hospital Reg. No.: PB/PTL/{rng.randint(1000, 9999)}"],
                [f"Patient Name: {p.name}", f"IP Registration No.: {ipd}"],
                [f"Date of Admission: {d(case.admitted)}", f"Date of Discharge: {d(case.discharged)}"],
                [f"Primary Diagnosis: {diagnosis}", f"ICD-10 Code: {icd}"],
                [f"Procedure: {procedure}"],
                [f"Treating Doctor: {doctor}", f"Total Hospital Bill (Rs.): {_money(case.billed)}"]],
               [0.55, 0.45], size=22, header=False)
    page.gap(20)
    page.text("Hospital Seal and Signature of Authorised Signatory", size=21, align="right")
    page.footer(FOOTER)
    return page, {"doc_type": "claim_form", "policy_no": case.policy_no, "insured_name": p.name,
                  "patient_name": p.name, "relationship": "Self", "sex": p.sex, "dob": p.dob.isoformat(),
                  "hospital": HOSPITAL["name"], "room": case.room, "admission_date": case.admitted.isoformat(),
                  "discharge_date": case.discharged.isoformat(), "diagnosis": diagnosis, "icd10": icd,
                  "claim_type": "Reimbursement", "claimed_amount": case.claimed, "billed_amount": case.billed,
                  "ip_no": ipd, "procedure": procedure, "doctor": doctor, "bank": bank[0], "ifsc": ifsc}


def _misspell(name: str, rng: random.Random) -> str:
    first, last = name.split(" ", 1)
    if len(last) > 4:
        return f"{first} {last[:-1]}"  # Singh -> Sing, Sharma -> Sharm
    return f"{first[:-1]}{first[-1] * 2} {last}"


def make_claim(idx: int, rng: random.Random, n_problems: int, prior_bill_nos: list[str]) -> ClaimCase:
    problems = rng.sample(PROBLEMS, n_problems)
    if not prior_bill_nos and "duplicate_bill" in problems:
        problems.remove("duplicate_bill")
    adm = "cataract" if "waiting_period" in problems else \
        rng.choice(["nstemi", "adhf", "pneumonia", "dengue", "appendicitis", "appendicitis", "cataract"])
    conds = {"nstemi": ["cad", "htn"], "adhf": ["htn", "hf"], "cataract": ["t2dm"]}.get(
        adm, rng.choice([[], ["t2dm"], ["htn"]]))
    person = make_person(rng, idx, Scenario(conds, [], [], adm))
    plan = rng.choice(PLANS)
    person.insurer = plan.insurer
    admitted = dt.date(2026, rng.randint(1, 10), rng.randint(1, 28))
    # first inception 3-7 years back (past the 36-month PED wait), renewed yearly; the current period covers the admission
    inception = admitted - dt.timedelta(days=365 * rng.randint(3, 7) + rng.randint(0, 300))
    if "waiting_period" in problems:
        inception = admitted - dt.timedelta(days=rng.randint(60, 400))  # cataract has a 24-month wait
    period_start = inception
    while period_start + dt.timedelta(days=365) <= admitted:
        period_start += dt.timedelta(days=365)
    if "policy_inactive" in problems:  # lapsed: last period ended before admission
        period_start -= dt.timedelta(days=365)
        period_start = min(period_start, admitted - dt.timedelta(days=380))
    period_end = period_start + dt.timedelta(days=364)
    cap = plan.room_cap_per_day()
    if "room_rent_over_cap" in problems and cap is None:
        problems.remove("room_rent_over_cap")
    over = [r for r, rate in ROOM_CATEGORIES.items() if cap is not None and rate > cap]
    if "room_rent_over_cap" in problems and not over:
        problems.remove("room_rent_over_cap")
    room = rng.choice(over) if "room_rent_over_cap" in problems else \
        rng.choice([r for r, rate in ROOM_CATEGORIES.items() if cap is None or rate <= cap])
    case = ClaimCase(f"C{idx:03d}", person, plan, person.policy, period_start, period_end, admitted,
                     admitted + dt.timedelta(days=ADMISSIONS[adm]["days"]), room, problems)
    case.inception = inception
    case.bill_no = rng.choice(prior_bill_nos) if "duplicate_bill" in problems else \
        f"IPB/{admitted.year}/{rng.randint(10000, 99999)}"

    p = person
    ds_page, ds = discharge(p, admitted, rng)
    labs = [lab_report(p, admitted - dt.timedelta(days=rng.randint(0, 2)), rng, 0, 2)]
    if "date_outside_window" in problems:
        labs.append(lab_report(p, admitted - dt.timedelta(days=rng.randint(45, 120)), rng, 0, 2))
    rx = prescription(p, case.discharged + dt.timedelta(days=rng.randint(5, 15)), rng, None)
    items = _bill_items(case, adm, [t for _, t in labs], ds["medications"], rng)
    if "unsupported_drug" in problems:
        given = {x["generic"] for x in ds["medications"]}
        extra = rng.choice([m for m in MEDS.values() if m.generic not in given and m.form == "Tab."])
        items.insert(5, {"head": "Pharmacy", "item": f"{extra.form} {extra.brand}", "qty": 30, "rate": 22,
                         "amount": 660, "unsupported": True})
    total = sum(i["amount"] for i in items)
    stated = total + rng.choice([4500, 8000, 12000]) if "bill_total_mismatch" in problems else None
    case.billed = stated or total
    case.claimed = case.billed + (rng.choice([5000, 15000, 25000]) if "claimed_exceeds_billed" in problems else 0)
    bill_name = _misspell(p.name, rng) if "name_mismatch" in problems else p.name
    bill_page, bill = hospital_bill(case, items, bill_name, ds["uhid"], ds["ipd_no"], stated, rng)
    receipt = payment_receipt(case, case.billed - bill["advance"], p.name, rng)
    diag, icd = ds["diagnoses"][0]["description"], ds["diagnoses"][0]["icd10"]
    if "diagnosis_mismatch" in problems:
        other = rng.choice([a for k, a in ADMISSIONS.items() if k != adm])
        diag, icd = other["diagnosis"], other["icd10"]
    form = claim_form(case, diag, icd, ds["ipd_no"], ds["consultant"], ds["procedures"], rng)
    sched = policy_schedule(case, rng)
    case.docs = [("claim_form", *form), ("policy_schedule", *sched), ("discharge_summary", ds_page, ds),
                 ("hospital_bill", bill_page, bill), ("payment_receipt", *receipt)]
    case.docs += [("lab_report", pg, t) for pg, t in labs] + [("prescription", *rx)]
    case.missing = None
    if "missing_document" in problems:
        case.missing = rng.choice(["payment_receipt", "discharge_summary", "hospital_bill"])
        case.docs = [x for x in case.docs if x[0] != case.missing]
    case.admission = adm
    return case
