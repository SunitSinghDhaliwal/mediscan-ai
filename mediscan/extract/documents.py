"""Printed, flowing documents: prescriptions, lab reports, discharge summaries, intake forms, and the
insurance set (hospital bill, payment receipt, claim form, policy schedule).

They are parsed from OCR lines: "Label: value" pairs (several per line, as table rows often hold two),
section headings with the text under them, and table rows recognised by their shape (bill items,
lab results, medicine lines).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from rapidfuzz import fuzz, process

from ..ocr.base import Line, OcrPage
from ..synth.catalog import LAB_TESTS, MEDS
from .validate import check

MONEY = r"(\d{1,3}(?:,\d{2,3})*(?:\.\d{2})|\d+\.\d{2})"


def money(s: str | None) -> float | None:
    if not s:
        return None
    m = re.search(r"\d[\d,]*(?:\.\d+)?", s.replace(" ", ""))
    try:
        return float(m.group(0).replace(",", "")) if m else None
    except ValueError:
        return None


@dataclass
class Parsed:
    doc_type: str
    fields: dict[str, dict] = field(default_factory=dict)
    tables: dict[str, list[dict]] = field(default_factory=dict)

    def put(self, key: str, value, conf: float, label: str, box=None, kind: str | None = None) -> None:
        if value in (None, "") and key in self.fields:
            return
        valid = None
        if kind and isinstance(value, str):
            value, valid = check(kind, value)
        c = conf if valid is not False else conf * 0.45
        self.fields[key] = {"value": value, "conf": round(float(c), 3), "label": label, "valid": valid,
                            "box": [round(v) for v in box] if box else None}


NO_COLON = {"Gross Total", "Less: Advance paid", "Balance paid at discharge"}


def _label_re(label: str) -> str:
    """Printed labels end in ':' - requiring it stops 'Room' or 'Follow-up' matching inside a value.
    A question ("Have you been treated for this before?") ends at its '?'."""
    parts = [re.escape(p) for p in re.split(r"\s+", label.strip())]
    tail = r"\s*[:;]?" if label in NO_COLON or label.endswith("?") else r"\s*[:;]"
    return r"(?<![A-Za-z])" + r"\s*".join(parts) + tail


def key_values(lines: list[Line], labels: dict[str, str]) -> dict[str, tuple[str, float, tuple]]:
    """labels: printed label -> output key. Splits every line at each label it contains."""
    order = sorted(labels, key=len, reverse=True)
    pats = [(lab, re.compile(_label_re(lab), re.I)) for lab in order]
    out: dict[str, tuple[str, float, tuple]] = {}
    for line in lines:
        text = line.text
        hits: list[tuple[int, int, str]] = []
        for lab, pat in pats:
            for m in pat.finditer(text):
                if any(not (m.end() <= a or m.start() >= b) for a, b, _ in hits):
                    continue
                hits.append((m.start(), m.end(), lab))
        hits.sort()
        for i, (a, b, lab) in enumerate(hits):
            end = hits[i + 1][0] if i + 1 < len(hits) else len(text)
            val = text[b:end].strip(" :;|-")
            key = labels[lab]
            if key not in out or (not out[key][0] and val):
                out[key] = (val, line.conf, line.box)
    return out


def sections(lines: list[Line], heads: dict[str, str]) -> dict[str, tuple[list[str], float]]:
    """Text under section headings (e.g. 'Final Diagnosis:'), up to the next heading."""
    out: dict[str, tuple[list[str], float]] = {}
    cur = None
    for line in lines:
        t = line.text.strip()
        hit = None
        for h, key in heads.items():
            if fuzz.ratio(t.lower().rstrip(":"), h.lower().rstrip(":")) >= 85 or t.lower().startswith(h.lower()):
                hit = key
                rest = t[len(h):].strip(" :") if t.lower().startswith(h.lower()) else ""
                out[key] = ([rest] if rest else [], line.conf)
                break
        if hit:
            cur = hit
            continue
        if cur and t and not t.startswith("SYNTHETIC"):
            out[cur][0].append(t)
    return out


def _lines(page: OcrPage) -> list[Line]:
    return [l for l in page.lines if l.text.strip()]


# ---- medicines ------------------------------------------------------------------------------------
_BRANDS = {f"{m.form} {m.brand}": m for m in MEDS.values()}


def find_med(text: str) -> tuple[str, object, int] | None:
    hit = process.extractOne(text, list(_BRANDS), scorer=fuzz.partial_ratio, score_cutoff=86)
    if not hit:
        hit = process.extractOne(text, [m.brand for m in MEDS.values()], scorer=fuzz.partial_ratio, score_cutoff=88)
        if not hit:
            return None
        m = MEDS[hit[0]]
        return f"{m.form} {m.brand}", m, hit[1]
    return hit[0], _BRANDS[hit[0]], hit[1]


FREQ = re.compile(r"\b(\d-\d-\d|SOS|OD|BD|TDS|TID|HS|stat)\b", re.I)
DUR = re.compile(r"\b(\d+\s*(?:days?|weeks?|months?)|continue|1 year|as needed)\b", re.I)


def med_row(text: str, conf: float) -> dict | None:
    hit = find_med(text)
    if not hit:
        return None
    name, m, score = hit
    f = FREQ.search(text)
    d = DUR.search(text)
    return {"name": name, "brand": m.brand, "generic": m.generic, "strength": m.strength,
            "frequency": f.group(1) if f else None, "duration": d.group(1) if d else None,
            "conf": round(conf * score / 100, 3)}


# ---- lab results ----------------------------------------------------------------------------------
NUM = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)(?![\w.])")


def lab_row(text: str, conf: float) -> dict | None:
    hit = process.extractOne(text, list(LAB_TESTS), scorer=fuzz.partial_ratio, score_cutoff=88)
    if not hit:
        return None
    t = LAB_TESTS[hit[0]]
    idx = text.lower().find(hit[0].lower()[:6])
    rest = text[idx + len(hit[0]):] if idx >= 0 else text
    nums = NUM.findall(rest.replace(",", ""))
    if not nums:
        return None
    value = float(nums[0])
    flag = "H" if t.high is not None and value > t.high else "L" if t.low is not None and value < t.low else "N"
    return {"test": t.name, "panel": t.panel, "value": nums[0], "value_num": value, "unit": t.unit,
            "ref_range": t.ref_text(), "flag": flag, "conf": round(conf, 3)}


# ---- per document type ----------------------------------------------------------------------------
def parse_prescription(page: OcrPage) -> Parsed:
    p = Parsed("prescription")
    ls = _lines(page)
    kv = key_values(ls, {"Patient Name": "patient_name", "Date": "date", "Age/Sex": "age_sex", "OPD No.": "opd_no",
                         "Reg. No.": "doctor_reg", "BP": "bp", "Pulse": "pulse", "Temp": "temp", "SpO2": "spo2",
                         "Weight": "weight", "C/O": "complaint", "Diagnosis": "diagnosis", "Advice": "advice",
                         "Follow-up": "follow_up"})
    kinds = {"date": "date", "follow_up": "date", "bp": "bp"}
    for k, (v, c, b) in kv.items():
        if k == "bp":
            v = v.replace("mmHg", "")
        p.put(k, v, c, k.replace("_", " ").capitalize(), b, kinds.get(k))
    if ls:
        p.put("clinic", ls[0].text, ls[0].conf, "Clinic", ls[0].box)
    doc = next((l for l in ls if l.text.startswith("Dr.")), None)
    if doc:
        p.put("doctor", doc.text.split(",")[0], doc.conf, "Doctor", doc.box)
    meds = []
    for l in ls:
        r = med_row(l.text, l.conf)
        if r and not any(x["name"] == r["name"] for x in meds) and "Diagnosis" not in l.text:
            r["box"] = [round(v) for v in l.box]
            meds.append(r)
    p.tables["medications"] = meds
    diag = p.fields.get("diagnosis", {}).get("value") or ""
    p.tables["diagnoses"] = [{"description": d.strip()} for d in diag.split(";") if d.strip()]
    return p


def parse_lab(page: OcrPage) -> Parsed:
    p = Parsed("lab_report")
    ls = _lines(page)
    kv = key_values(ls, {"Patient Name": "patient_name", "Lab ID": "lab_id", "Age / Sex": "age_sex",
                         "Collected On": "collected_on", "Referred By": "referred_by", "Reported On": "reported_on"})
    for k, (v, c, b) in kv.items():
        p.put(k, v, c, k.replace("_", " ").capitalize(), b)
    if "collected_on" in p.fields:
        d, ok = check("date", str(p.fields["collected_on"]["value"]))
        p.put("date", d if ok else p.fields["collected_on"]["value"], p.fields["collected_on"]["conf"], "Date",
              p.fields["collected_on"]["box"], "date")
    if ls:
        p.put("lab", ls[0].text, ls[0].conf, "Laboratory", ls[0].box)
    rows = []
    for l in ls:
        r = lab_row(l.text, l.conf)
        if r and not any(x["test"] == r["test"] for x in rows):
            r["box"] = [round(v) for v in l.box]
            rows.append(r)
    p.tables["results"] = rows
    return p


DS_HEADS = {"Final Diagnosis": "diagnosis", "History of Present Illness": "history", "Known Allergies": "allergies",
            "Course in Hospital": "course", "Procedures Done": "procedures", "Condition at Discharge": "condition",
            "Discharge Medications": "medications", "Advice": "advice"}


def parse_discharge(page: OcrPage) -> Parsed:
    p = Parsed("discharge_summary")
    ls = _lines(page)
    kv = key_values(ls, {"Patient Name": "patient_name", "UHID": "uhid", "Age / Sex": "age_sex", "IPD No.": "ipd_no",
                         "Date of Admission": "admission_date", "Date of Discharge": "discharge_date",
                         "Consultant": "consultant", "Department": "department"})
    for k, (v, c, b) in kv.items():
        p.put(k, v, c, k.replace("_", " ").capitalize(), b, "date" if k.endswith("_date") else None)
    sec = sections(ls, {h + ":": k for h, k in DS_HEADS.items()} | DS_HEADS)
    diags = []
    for t in sec.get("diagnosis", ([], 0))[0]:
        t = re.sub(r"^\d+[.)]\s*", "", t).strip()
        if t:
            diags.append({"description": t})
    p.tables["diagnoses"] = diags
    meds = []
    for t in sec.get("medications", ([], 0))[0]:
        r = med_row(t, sec["medications"][1])
        if r and not any(x["name"] == r["name"] for x in meds):
            meds.append(r)
    p.tables["medications"] = meds
    for k in ("history", "allergies", "course", "procedures", "advice"):
        if k in sec:
            p.put(k, " ".join(sec[k][0]), sec[k][1], k.capitalize())
    if diags:
        p.put("primary_diagnosis", diags[0]["description"], sec["diagnosis"][1], "Primary diagnosis")
    return p


BILL_ROW = re.compile(r"^\s*(\S{0,3})\s+(.+?)\s+(\S{1,3})\s+" + MONEY + r"\s+" + MONEY + r"\s*$")


def parse_bill(page: OcrPage) -> Parsed:
    p = Parsed("hospital_bill")
    ls = _lines(page)
    kv = key_values(ls, {"Bill No.": "bill_no", "Bill Date": "bill_date", "Patient Name": "patient_name",
                         "UHID": "uhid", "IPD No.": "ipd_no", "Room": "room", "Date of Admission": "admission_date",
                         "Date of Discharge": "discharge_date", "Gross Total": "gross_total",
                         "Less: Advance paid": "advance", "Balance paid at discharge": "balance"})
    for k, (v, c, b) in kv.items():
        if k in ("gross_total", "advance", "balance"):
            v = money(v)
        p.put(k, v, c, k.replace("_", " ").capitalize(), b,
              "date" if k.endswith("_date") or k == "bill_date" else "code3" if k in ("bill_no", "ipd_no") else None)
    items = []
    for l in ls:
        m = BILL_ROW.match(l.text)
        if not m:
            continue
        sno, name, qty, rate, amount = m.group(1), m.group(2), m.group(3), money(m.group(4)), money(m.group(5))
        sno = re.sub(r"\D", "", sno.translate(str.maketrans("lIZzSsOo|", "112255001")))
        name = re.sub(r"^\d+\s+", "", name).strip()
        q = re.sub(r"\D", "", qty.translate(str.maketrans("lIZzSsOo|", "112255001")))
        q = int(q) if q else (round(amount / rate) if rate else 1)
        head = "Consumables" if name.lower().startswith("consumables") else None
        items.append({"sno": int(sno) if sno else None, "item": name.replace("Consumables:", "").strip(), "head": head,
                      "qty": q, "rate": rate,
                      "amount": amount, "conf": round(l.conf, 3), "box": [round(v) for v in l.box],
                      "maths_ok": rate is not None and amount is not None and abs(q * rate - amount) < 1})
    p.tables["items"] = items
    p.put("items_total", round(sum(i["amount"] or 0 for i in items), 2), min([i["conf"] for i in items] or [0.5]),
          "Sum of line items")
    return p


def parse_receipt(page: OcrPage) -> Parsed:
    p = Parsed("payment_receipt")
    kv = key_values(_lines(page), {"Receipt No.": "receipt_no", "Date": "date", "Received from": "received_from",
                                   "Against Bill No.": "bill_no", "Amount": "amount", "Payment Mode": "mode"})
    for k, (v, c, b) in kv.items():
        if k == "amount":
            v = money(v)
        p.put(k, v, c, k.replace("_", " ").capitalize(), b, "date" if k == "date" else "code3" if k == "bill_no" else None)
    return p


CLAIM_A = {"Policy No.": "policy_no", "Company / TPA ID": "tpa_id", "Name of Primary Insured": "insured_name",
           "Relationship of patient": "relationship", "Name of Patient": "patient_name", "Gender": "sex",
           "Date of Birth": "dob", "Mobile": "phone", "Address": "address", "Name of Hospital": "hospital",
           "Room category": "room", "Date of Admission": "admission_date", "Date of Discharge": "discharge_date",
           "Diagnosis": "diagnosis", "Total Amount Claimed (Rs.)": "claimed_amount", "Bank Name": "bank",
           "IFSC Code": "ifsc", "Signature of Insured": "signature", "Date": "signed_on"}
CLAIM_B = {"Name of Hospital": "b_hospital", "Hospital Reg. No.": "b_hospital_reg", "Patient Name": "b_patient_name",
           "IP Registration No.": "b_ip_no", "Date of Admission": "b_admission_date",
           "Date of Discharge": "b_discharge_date", "Primary Diagnosis": "b_diagnosis", "ICD-10 Code": "icd10",
           "Procedure": "procedure", "Treating Doctor": "doctor", "Total Hospital Bill (Rs.)": "billed_amount"}


def parse_claim_form(page: OcrPage) -> Parsed:
    p = Parsed("claim_form")
    ls = _lines(page)
    split = next((i for i, l in enumerate(ls) if "PART B" in l.text.upper()), len(ls))
    for part, labels in ((ls[:split], CLAIM_A), (ls[split:], CLAIM_B)):
        for k, (v, c, b) in key_values(part, labels).items():
            if k in ("claimed_amount", "billed_amount"):
                v = money(v)
            kind = "date" if k.endswith(("_date", "dob", "signed_on")) else "phone" if k == "phone" else \
                {"icd10": "icd10", "policy_no": "policy"}.get(k)
            p.put(k, v, c, k.replace("b_", "").replace("_", " ").capitalize(), b, kind)
    return p


def parse_policy(page: OcrPage) -> Parsed:
    p = Parsed("policy_schedule")
    ls = _lines(page)
    kv = key_values(ls, {"Policy Number": "policy_no", "Product": "product", "Insured Name": "insured_name",
                         "Date of Birth": "dob", "Gender": "sex", "Relationship": "relationship",
                         "Policy Period": "period", "First Inception": "inception", "Sum Insured": "sum_insured",
                         "Co-payment": "copay", "Room Rent Limit": "room_rent", "TPA": "tpa"})
    for k, (v, c, b) in kv.items():
        if k == "sum_insured":
            v = money(v)
        if k == "copay":
            v = int(re.sub(r"\D", "", v) or 0)
        p.put(k, v, c, k.replace("_", " ").capitalize(), b,
              "date" if k in ("dob", "inception") else "policy" if k == "policy_no" else None)
    per = p.fields.get("period", {}).get("value") or ""
    ds = re.findall(r"\d{1,2}/\d{1,2}/\d{4}", per)
    if len(ds) == 2:
        p.put("period_start", ds[0], p.fields["period"]["conf"], "Policy start", None, "date")
        p.put("period_end", ds[1], p.fields["period"]["conf"], "Policy end", None, "date")
    if ls:
        p.put("insurer", re.sub(r"\s*INSURANCE COMPANY LTD\.?", "", ls[0].text, flags=re.I).title(), ls[0].conf,
              "Insurer", ls[0].box)
    sec = sections(ls, {"Pre-existing diseases declared:": "ped", "Waiting periods:": "waiting",
                        "Permanent exclusions:": "exclusions"})
    if "ped" in sec:
        ped = " ".join(sec["ped"][0])
        p.put("ped", [] if ped.strip().lower() in ("none", "") else [x.strip() for x in ped.split(",") if x.strip()],
              sec["ped"][1], "Pre-existing diseases")
    return p


INTAKE = {"Name": "name", "DOB (DD/MM/YYYY)": "dob", "DOB (MM/DD/YYYY)": "dob", "Date of Birth": "dob", "DOB": "dob",
          "Age": "age", "Address": "address", "City": "city",
          "State": "state", "PIN Code": "pin", "Zip Code": "pin", "Zip": "pin", "Email": "email", "Phone": "phone",
          "Emergency Contact Name": "emergency_contact_name", "Relationship to Patient": "relationship",
          "Provider": "insurance_provider", "Policy number": "policy_number", "Group Number": "group_number",
          "Policyholder Name": "policyholder_name", "Primary Reason for Visit": "reason_for_visit",
          "Duration": "duration", "If yes, list medications": "medications", "If yes, list allergies": "allergies",
          "If yes, list procedures/dates": "surgeries", "Occupation": "occupation", "Pharmacy Name": "pharmacy_name",
          "Signature": "signature", "Date": "signature_date",
          # labels that only stop the value before them
          "Preferred Contact Method": "_preferred_contact", "Have you been treated for this before?": "_treated",
          "Phone Number": "pharmacy_phone", "Gender": "_gender", "Relationship to Patient": "relationship"}


def parse_intake(page: OcrPage) -> Parsed:
    p = Parsed("intake")
    lines = _lines(page)
    # US-style forms print "DOB (MM/DD/YYYY)": read every date on the form month first (stored as DD/MM/YYYY)
    date_kind = "date_mdy" if re.search(r"\bMM\s*/\s*DD\b", page.text) else "date"
    for k, (v, c, b) in key_values(lines, INTAKE).items():
        if k.startswith("_"):
            continue
        p.put(k, v, c, k.replace("_", " ").capitalize(), b, date_kind if k in ("dob", "signature_date") else None)
    # the emergency contact's phone shares its row with the name ("Phone:" alone is the patient's own)
    for line in lines:
        if re.search(r"emergency contact", line.text, re.I):
            kv = key_values([line], {"Emergency Contact Name": "_name", "Phone": "emergency_contact_phone"})
            if kv.get("emergency_contact_phone", ("",))[0]:
                v, c, b = kv["emergency_contact_phone"]
                p.put("emergency_contact_phone", v, c, "Emergency contact phone", b)
            break
    meds = []
    for m in re.split(r"[,;]", str(p.fields.get("medications", {}).get("value") or "")):
        r = med_row(m, p.fields["medications"]["conf"]) if m.strip() else None
        if r:
            meds.append(r)
    p.tables["medications"] = meds
    return p


PARSERS = {"prescription": parse_prescription, "lab_report": parse_lab, "discharge_summary": parse_discharge,
           "hospital_bill": parse_bill, "payment_receipt": parse_receipt, "claim_form": parse_claim_form,
           "policy_schedule": parse_policy, "intake": parse_intake}
