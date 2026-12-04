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
from .validate import DIGIT_FIX, LETTER_FIX, check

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


# The IRDAI standard claim form: Part A (insured) and Part B (hospital) are separate pages, each in lettered
# sections. Labels repeat across sections ("Name" is the insured in A and the patient in C), so each section is
# read with its own labels. Values are written one capital per box and come back as "05 08 26" or "B H A T I A".
IRDAI_SECTIONS = {
    "A": [("DETAILS OF PRIMARY INSURED'S BANK ACCOUNT", {"PAN": "pan", "Account Number": "account_no",
                                                        "Bank Name and Branch": "bank", "IFSC Code": "ifsc"}),
          ("DETAILS OF PRIMARY INSURED", {"Policy No": "policy_no", "Sl. No/ Certificate No": "_cert",
                                          "Company/ TPA ID No": "tpa_id", "Name": "insured_name", "Address": "address",
                                          "City": "city", "State": "state", "Pin Code": "pin", "Phone No": "phone",
                                          "Email ID": "email"}),
          ("DETAILS OF INSURANCE HISTORY", {}),
          ("DETAILS OF INSURED PERSON HOSPITALIZED", {"Name": "patient_name", "Date of Birth": "dob"}),
          ("DETAILS OF HOSPITALIZATION", {"Name of Hospital where Admitted": "hospital", "Date of Admission": "admission_date",
                                          "Time": "_time", "Date of Discharge": "discharge_date",
                                          "System of Medicine": "system_of_medicine"}),
          ("DETAILS OF CLAIM", {}),
          ("DETAILS OF BILLS ENCLOSED", {})],
    "B": [("DETAILS OF HOSPITAL", {"Name of the hospital": "hospital", "Hospital ID": "hospital_id",
                                   "Type of Hospital": "_type", "Name of the treating doctor": "doctor",
                                   "Qualification": "doctor_qualification",
                                   "Registration No. with State Code": "doctor_reg"}),
          ("DETAILS OF THE PATIENT ADMITTED", {"Name of the Patient": "patient_name", "IP Registration Number": "ip_no",
                                               "Gender": "_sex", "Date of birth": "dob", "Date of Admission": "admission_date",
                                               "Time": "_time", "Date of Discharge": "discharge_date"}),
          ("DETAILS OF AILMENT DIAGNOSED", {"Primary Diagnosis": "_primary", "Additional Diagnosis": "_additional",
                                            "Co-morbidities": "_co", "Procedure 1": "procedure", "Procedure 2": "_p2",
                                            "Procedure 3": "_p3", "Details of Procedure": "_pd",
                                            "Pre-authorization Number": "preauth_no"}),
          ("CLAIM DOCUMENTS SUBMITTED", {}),
          ("ADDITIONAL DETAILS IN CASE OF NON NETWORK HOSPITAL", {}),
          ("DECLARATION BY THE HOSPITAL", {"Date": "signed_on", "Place": "place"})],
}
_ICD = re.compile(r"^\s*([A-TV-Z](?:[\s|]*[\dO]){2}(?:[\s|]*\.?(?:[\s|]*[\dO]){1,2})?)\b\s*(.*)$")


_BOX_RULES = re.compile(r"[\[\]|{}©®]")


def _clean(t: str) -> str:
    return " ".join(_BOX_RULES.sub(" ", t).split())


_NEXT_FIELD = re.compile(r"\s(?:[a-m]\)|(?:i{1,3}|iv|vi{0,3})[.)])(?:\s|$)")
# the next field's letter glued to the value by OCR: "PMC/19055g)Phone No", "0 7 01 26. ag)"
_GLUED_FIELD = re.compile(r"(?:(?<=[\d.,;:])|\s)[a-z]{1,2}\)")


def _tidy(v: str, keep_rules: bool = False) -> str:
    """Cuts at the next field's letter ("... g) Phone No." / "ii.") and drops the box rules OCR reads as
    '|', ']', '[' (kept with keep_rules, for digit boxes where one of them may be a written 1)."""
    v = _NEXT_FIELD.split(f" {v} ")[0]
    v = _GLUED_FIELD.split(v)[0]
    v = re.sub(r"(?:\s[()])+\s*$", "", v)  # a lone bracket left at the end: "HSP 30229 )"
    return " ".join((v if keep_rules else _BOX_RULES.sub(" ", v)).split())


# A handwritten 1 in a box that survives the box-wall removal comes back as one of these
_BOX_ONE = str.maketrans({"}": "1", "{": "1", "]": "1", "[": "1", "|": "1", "J": "1"})


def _box_digits(raw: str, n: tuple[int, ...]) -> str:
    """Digits written one per box (PIN, phone, account): box rules are dropped first; if that leaves the wrong
    number of digits, they are read as 1s instead."""
    first = re.sub(r"\D", "", _BOX_RULES.sub("", raw).translate(DIGIT_FIX))
    if not n or len(first) in n:
        return first
    second = re.sub(r"\D", "", raw.translate(_BOX_ONE).translate(DIGIT_FIX))
    return second if len(second) in n else first


def _letters(v: str) -> str:
    """Names: a digit inside a word of letters is a misread letter ('C1TYCARE', 'SHAL1NI')."""
    def fix(t: str) -> str:
        if re.fullmatch(r"\d+(?:st|nd|rd|th)\W*", t, re.I):  # 10th, 2nd
            return t
        if any(c.isdigit() for c in t) and sum(c.isalpha() for c in t) >= sum(c.isdigit() for c in t):
            return t.translate(LETTER_FIX)
        return t
    return " ".join(fix(t) for t in v.split())


def _uncomb(v: str) -> str:
    """'B H A T I A  S U N I L' -> 'BHATIASUNIL'-style runs are joined; ordinary text is left alone."""
    toks = v.split()
    if len(toks) >= 4 and sum(len(t) for t in toks) / len(toks) < 1.6:
        return "".join(toks)
    return v


def _box_date(v: str) -> str:
    """D D M M Y Y boxes -> DD/MM/YYYY (the validator takes it from there)."""
    d = re.sub(r"\D", "", _BOX_RULES.sub("", v).translate(DIGIT_FIX))
    if len(d) not in (6, 8):  # a 1 read as a box rule: "0 7 0] 26", "| } 0} 26"
        d = _box_digits(v, (6, 8))
    if len(d) == 6:
        return f"{d[:2]}/{d[2:4]}/20{d[4:]}" if int(d[4:]) < 40 else f"{d[:2]}/{d[2:4]}/19{d[4:]}"
    if len(d) == 8:
        return f"{d[:2]}/{d[2:4]}/{d[4:]}"
    return v


def _irdai_sections(ls: list[Line], part: str) -> dict[str, list[Line]]:
    heads = sorted(IRDAI_SECTIONS[part], key=lambda h: -len(h[0]))
    out: dict[str, list[Line]] = {}
    cur = None
    for line in ls:
        t = re.sub(r"[^A-Z' ]", "", line.text.upper()).strip()
        hit = next((h for h, _ in heads if len(t) <= len(h) + 24 and fuzz.ratio(t[:len(h)], h) >= 88), None)
        if hit:
            cur = hit
            out.setdefault(cur, [])
            continue
        if cur:
            out[cur].append(line)
    return out


def _parse_irdai(p: Parsed, ls: list[Line], part: str) -> None:
    secs = _irdai_sections(ls, part)
    labels = dict(IRDAI_SECTIONS[part])
    names = {"insured_name", "patient_name", "doctor", "hospital", "city", "state", "bank", "address"}
    for head, lines in secs.items():
        for k, (v, c, b) in key_values(lines, labels[head]).items():
            if k.startswith("_") and k not in ("_primary",):
                continue
            raw, v = _tidy(v, keep_rules=True), _tidy(v)
            if k == "_primary":
                m = _ICD.match(v)
                code, desc = (re.sub(r"[\s|]", "", m.group(1)), m.group(2).strip()) if m else ("", v)
                desc = re.split(r"\b(?:i{1,3}|iv)\.\s*Procedure", desc)[0].strip()
                if code:
                    p.put("icd10", code, c, "ICD-10 code", b, "icd10")
                if desc:
                    p.put("diagnosis", desc, c, "Diagnosis", b)
                continue
            if k in ("admission_date", "discharge_date", "dob", "signed_on"):
                p.put(k, _box_date(raw), c, k.replace("_", " ").capitalize(), b, "date")
                continue
            if k in BOX_DIGITS:
                p.put(k, _box_digits(raw, BOX_DIGITS[k]) or v, c, k.replace("_", " ").capitalize(), b,
                      {"pin": "pin", "phone": "phone", "account_no": "account", "doctor_phone": "phone"}[k])
                continue
            v = _uncomb(v)
            if k in names:
                v = (v if k == "address" else _letters(v)).title()
            elif k in ("policy_no", "tpa_id", "pan", "ifsc", "ip_no", "doctor_reg", "hospital_id"):
                if re.match(r"[|\[\]{}]\s*[A-Z]", raw):  # a boxed I read as a box rule: "|PD/2026/8265"
                    v = "I" + v
                v = v.replace(" ", "")
            kind = {"policy_no": "policy", "pan": "pan", "ifsc": "ifsc"}.get(k)
            p.put(k, v, c, k.replace("_", " ").capitalize(), b, kind)
    _irdai_fallbacks(p, secs, part)
    if part == "A":
        for line in secs.get("DETAILS OF CLAIM", []):  # "ii. Hospitalization Expenses", not "Pre-hospitalization"
            m = re.search(r"(?<![-A-Za-z])Hospitali[sz]ation\s*Expenses\W*(?:Rs\.?)?\s*(\d[\d\s,]{2,})", _clean(line.text), re.I)
            if m:
                p.put("hospitalization_expenses", money(m.group(1)), line.conf, "Hospitalization expenses", line.box)
                break
        for line in secs.get("DETAILS OF CLAIM", []):  # the first "Total Rs." is the treatment expenses claimed
            m = re.search(r"\bTotal\b\W*(?:Rs\.?)?\s*([\d][\d\s,]{2,})", _clean(line.text), re.I)
            if m:
                p.put("claimed_amount", money(m.group(1)), line.conf, "Total amount claimed", line.box)
                break
        if "claimed_amount" not in p.fields and "hospitalization_expenses" in p.fields:
            f = p.fields["hospitalization_expenses"]
            p.put("claimed_amount", f["value"], f["conf"], "Total amount claimed", f["box"])
        for line in secs.get("DETAILS OF BILLS ENCLOSED", []):
            m = re.search(r"Main\s*Bill\W*([\d][\d\s,]{2,})", _clean(line.text), re.I)
            if m:
                p.put("billed_amount", money(m.group(1)), line.conf, "Hospital main bill", line.box)
                break
        bills = _irdai_bills(secs.get("DETAILS OF BILLS ENCLOSED", []))
        if bills:
            p.tables["bills"] = bills
        _reconcile_amounts(p)
    else:
        _diagnosis_overflow(p, secs.get("DETAILS OF AILMENT DIAGNOSED", []))
        for line in secs.get("DETAILS OF THE PATIENT ADMITTED", []):
            m = re.search(r"Total\s*claimed\s*amount\W*([\d][\d\s,]{2,})", _clean(line.text), re.I)
            if m:
                p.put("claimed_amount", money(m.group(1)), line.conf, "Total claimed amount", line.box)
                break


def _diagnosis_overflow(p: Parsed, lines: list[Line]) -> None:
    """The description box holds two written lines; the second sits on its own row, left of the procedures."""
    if "diagnosis" not in p.fields:
        return
    for i, line in enumerate(lines[:-1]):
        if not re.search(r"Primary\s*Diagnosis", line.text, re.I):
            continue
        split = next((w.box[0] for j, w in enumerate(line.words)
                      if w.text.lower().startswith("procedure") or (j + 1 < len(line.words) and
                                                                   line.words[j + 1].text.lower().startswith("procedure")
                                                                   and re.fullmatch(r"[ivx]+\.", w.text))), None)
        nxt = lines[i + 1]
        if split is None or re.search(r"Diagnosis|Co-?morbidit", nxt.text, re.I):
            return
        more = _clean(" ".join(w.text for w in nxt.words if w.box[2] < split))
        if more and ":" not in more:
            f = p.fields["diagnosis"]
            p.put("diagnosis", f"{f['value']} {more}", f["conf"], f["label"], f["box"])
        return


BOX_DIGITS = {"pin": (6,), "phone": (10,), "doctor_phone": (10,), "account_no": tuple(range(9, 19))}
_TOWARDS = ["Hospital Main Bill", "Pre-hospitalization Bills", "Post-hospitalization Bills", "Pharmacy Bills"]


def _irdai_fallbacks(p: Parsed, secs: dict[str, list[Line]], part: str) -> None:
    """Fields whose printed label OCR garbled past the label patterns ("ciyy", "eAddress)", "DateofDischae")."""
    loose = {"A": {"DETAILS OF INSURED PERSON HOSPITALIZED": [("dob", r"Date\s*of\s*B[il]\w{1,4}")],
                   "DETAILS OF HOSPITALIZATION": [("admission_date", r"Date\s*of\s*Adm\w*"),
                                                  ("discharge_date", r"Date\s*of\s*Disch?\w*")]},
             "B": {"DETAILS OF THE PATIENT ADMITTED": [("dob", r"Date\s*of\s*b[il]\w{1,4}"),
                                                      ("admission_date", r"Date\s*of\s*Adm\w*"),
                                                      ("discharge_date", r"Date\s*of\s*Disch?\w*")]}}
    for head, pats in loose.get(part, {}).items():
        for key, pat in pats:
            if p.fields.get(key, {}).get("value") not in (None, ""):
                continue
            for line in secs.get(head, []):
                m = re.search(pat + r"\s*[:;.]?\s*(.+)$", line.text, re.I)
                if m:
                    d = _box_date(_tidy(m.group(1), keep_rules=True))
                    if re.match(r"\d{2}/\d{2}/\d{4}$", d):
                        p.put(key, d, line.conf * 0.9, key.replace("_", " ").capitalize(), line.box, "date")
                        break
    if part == "A":
        for line in secs.get("DETAILS OF PRIMARY INSURED", []):
            t = line.text
            if "address" not in p.fields:
                m = re.search(r"Ad+re[s5]+\W*\s*(.+)$", t, re.I)
                if m and _tidy(m.group(1)):
                    p.put("address", _uncomb(_tidy(m.group(1))).title(), line.conf * 0.9, "Address", line.box)
            if "city" not in p.fields:  # "<City:> CHANDIGARH State: CHANDIGARH"
                m = re.match(r"\s*(\S{2,7})\s+(.+?)\s+State\s*[:;]", t)
                if m and fuzz.ratio(m.group(1).lower().strip(":;"), "city") >= 50 and _tidy(m.group(2)):
                    p.put("city", _letters(_uncomb(_tidy(m.group(2)))).title(), line.conf * 0.9, "City", line.box)
    else:
        for line in secs.get("DETAILS OF HOSPITAL", []):
            m = re.search(r"Phone\s*N\w*\W*([\d\s|\]\[}{J]{10,})", line.text, re.I)
            if m and "doctor_phone" not in p.fields:
                p.put("doctor_phone", _box_digits(m.group(1), (10,)), line.conf, "Doctor phone", line.box, "phone")
        for line in secs.get("DETAILS OF AILMENT DIAGNOSED", []):
            m = re.search(r"give\s*reason\s*[:;]?\s*(.+)$", line.text, re.I)
            if m and re.search(r"[A-Za-z]{3}", _tidy(m.group(1))):
                p.put("preauth_reason", _tidy(m.group(1)), line.conf, "Reason pre-authorization not obtained", line.box)


def _irdai_bills(lines: list[Line]) -> list[dict]:
    """Rows of "Details of bills enclosed": Sl. No, Bill No, Date (boxes), Issued by, Towards, Amount."""
    rows = []
    for line in lines:
        t = _clean(line.text)
        m = re.match(r"^\s*(\d{1,2})\s*[.,]?\s+(.*)$", t)
        if not m:
            continue
        rest = m.group(2)
        tw = None
        for name in _TOWARDS:
            hit = re.search(r"\s*".join(re.escape(w) for w in name.split()), rest, re.I)
            if hit:
                tw = (name, hit.start(), hit.end())
                break
        before, after = (rest[:tw[1]], rest[tw[2]:]) if tw else (rest, "")
        toks = before.split()
        bill_no = next((x for x in toks if "/" in x or (len(x) >= 5 and any(c.isdigit() for c in x)
                                                         and any(c.isalpha() for c in x))), "")
        if bill_no and bill_no[:1].isdigit() and re.match(r"\d[A-Za-z]", bill_no):  # "1PB/2026/..." -> "IPB/..."
            bill_no = bill_no[0].translate(LETTER_FIX) + bill_no[1:]
        after_no = toks[toks.index(bill_no) + 1:] if bill_no in toks else toks
        caps = []
        for x in reversed(after_no):  # the issuer: the capital words just before "Towards"
            if re.fullmatch(r"[A-Z][A-Z&.'-]{2,}", x):
                caps.insert(0, x)
            elif caps:
                break
        amt = re.search(r"(\d[\d,]{2,}(?:\.\d{2})?)\s*$", after.strip())
        if not bill_no and not amt:
            continue
        rows.append({"bill_no": bill_no, "issued_by": " ".join(caps), "towards": tw[0] if tw else "",
                     "amount": money(amt.group(1)) if amt else None, "conf": round(line.conf, 3),
                     "box": [round(v) for v in line.box]})
    return rows


def _reconcile_amounts(p: Parsed) -> None:
    """The same rupee amount written in two places (expenses claimed, main bill): when one reading has a single
    extra digit (a box wall read as a digit), the shorter one is taken and flagged for review."""
    bill = p.fields.get("billed_amount", {}).get("value")
    if not isinstance(bill, (int, float)) or not bill:
        return
    b = str(int(bill))
    for k in ("hospitalization_expenses", "claimed_amount"):
        f = p.fields.get(k)
        v = f.get("value") if f else None
        if not isinstance(v, (int, float)) or v == bill:
            continue
        s = str(int(v))
        if len(s) == len(b) + 1 and any(s[:i] + s[i + 1:] == b for i in range(len(s))):
            p.put(k, float(bill), min(f["conf"], 0.7), f["label"], f["box"])
    exp, claimed = p.fields.get("hospitalization_expenses"), p.fields.get("claimed_amount")
    if exp and claimed and exp.get("value") == bill and claimed.get("value") != bill:
        # two readings agree (expenses claimed, main bill) and the "Total" box disagrees: the total is the misread
        p.put("claimed_amount", float(bill), min(claimed["conf"], 0.7), claimed["label"], claimed["box"])


_PART_MARK = re.compile(r"FILLED\s*IN\s*BY\s*THE\s*(INSURED|HOSPITAL)", re.I)


def _irdai_parts(ls: list[Line]) -> list[tuple[str, list[Line]]]:
    """A file can hold both parts (a two-page PDF): split it where each part's header says who fills it in."""
    marks = [(i, "A" if m.group(1).upper() == "INSURED" else "B") for i, l in enumerate(ls)
             if (m := _PART_MARK.search(l.text))]
    if len(marks) < 2:
        return []
    out = []
    for n, (i, part) in enumerate(marks):
        start = max(0, i - 1) if n else 0  # the title line just above the header belongs to this part
        end = max(0, marks[n + 1][0] - 1) if n + 1 < len(marks) else len(ls)
        out.append((part, ls[start:end]))
    return out


def parse_claim_form(page: OcrPage) -> Parsed:
    p = Parsed("claim_form")
    ls = _lines(page)
    upper = page.text.upper()
    if re.search(r"DETAILS\s+OF\s+(PRIMARY\s+INSURED|HOSPITAL\b|THE\s+PATIENT\s+ADMITTED)", upper):
        part = "B" if re.search(r"PART\s*B\b|FILLED\s+IN\s+BY\s+THE\s+HOSPITAL", upper) else "A"
        p.put("part", part, 1.0, "Claim form part")
        # the rotated "SECTION A/B/..." labels down the right edge are read as stray letters at the end of values
        edge = page.width * 0.945
        ls = [l for l in (Line([w for w in l.words if w.box[0] < edge], l.block) for l in ls) if l.words]
        both = _irdai_parts(ls)
        if len({prt for prt, _ in both}) == 2:
            # Part A and Part B in one file: Part A's values come first (the insured's own account), Part B adds
            # the hospital's fields (doctor, ICD-10, diagnosis, ...) and fills in what Part A left empty
            p.put("part", "A+B", 1.0, "Claim form part")
            for prt, seg in sorted(both, key=lambda x: x[0]):
                q = Parsed("claim_form")
                _parse_irdai(q, seg, prt)
                for k, f in q.fields.items():
                    if p.fields.get(k, {}).get("value") in (None, "", []):
                        p.fields[k] = f
                for k, rows in q.tables.items():
                    p.tables.setdefault(k, []).extend(rows)
            return p
        _parse_irdai(p, ls, part)
        return p
    # the older one-page layout (Part A and Part B as two tables on one page)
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


# ---- medical certificate (Indian Medical Council Regulations 2002, Appendix 2) ----------------------------
# The certificate is prose with blanks the doctor fills in, so it is read from the page text as a whole.
_TITLES_RE = r"(?:Shri|Smt\.?|Sh\.?|Mr\.?|Mrs\.?|Ms\.?|Kumari|Kum\.?|Master|Baby)\s+"
_NOT_CERTIFY = r"(?:(?!certify).)*?"


def _find_line(ls: list[Line], needle: str) -> Line | None:
    n = needle.lower().split()[:2]
    return next((l for l in ls if n and all(w in l.text.lower() for w in n)), None)


def parse_certificate(page: OcrPage) -> Parsed:
    p = Parsed("medical_certificate")
    ls = _lines(page)
    text = " ".join(" ".join(l.text for l in ls).split())

    def put(key: str, value: str | None, label: str, kind: str | None = None, conf: float | None = None) -> None:
        value = (value or "").strip(" ,.:;-|")
        if not value:
            return
        line = _find_line(ls, value)
        c = conf if conf is not None else (line.conf if line else 0.6)
        p.put(key, value, c, label, line.box if line else None, kind)

    if ls:
        put("clinic", ls[0].text, "Hospital / clinic")
    m = re.search(r"(Dr\.?\s*[A-Z][A-Za-z.' ]+?)\s*,\s*(?:MBBS|BDS|BAMS|BHMS|BUMS|MD|MS|DNB)", text)
    if m:
        put("doctor", re.sub(r"^Dr\.?\s*", "Dr. ", m.group(1)), "Doctor")
    m = re.search(r"\bNo\.?\s*[:;]?\s*([A-Z]{1,5}\s*/\s*\d{2,4}\s*/\s*\d+)", text)
    if m:
        put("certificate_no", m.group(1).replace(" ", ""), "Certificate no.")
    m = re.search(r"\bDate\s*[:;]?\s*(\d{1,2}\s*[-/. ]\s*(?:\d{1,2}|[A-Za-z]{3,9})\s*[-/. ,]\s*\d{2,4})", text)
    if m:
        put("date", m.group(1), "Date", "date")
    m = re.search(r"Address\s*[:;]\s*(.+?)(?=\s+Identification\s+marks|\s+I,\s*Dr|$)", text, re.I)
    if m:
        put("address", m.group(1), "Address")
    marks = []
    for l in ls:
        mm = re.match(r"^\s*([12])\s*[.)]\s*(.{3,})$", l.text)
        if mm and not re.search(r"certify|signature|council", mm.group(2), re.I):
            marks.append(mm.group(2).strip())
    if marks:
        put("identification_marks", "; ".join(marks[:2]), "Identification marks")
    # the leave paragraph and the fitness paragraph each start "I, Dr. ... certify hereby that ..."
    leave_who = re.search(r"certify\s+hereby\s+that\s+(" + _NOT_CERTIFY + r")\s*whose\s+signature", text, re.I)
    fit_who = re.search(r"certify\s+hereby\s+that\s+(" + _NOT_CERTIFY + r")\s*on\s+restoration", text, re.I)
    illness = re.search(r"suffering\s+from\s+(.*?)\s*and\s+I\s+consider", text, re.I)
    absence = re.search(r"absence\s+from\s+duty\s+of\s+(.*?)\s*with\s+effect\s+from", text, re.I)
    start = re.search(r"with\s+effect\s+from\s+(.*?)\s*is\s+absolutely", text, re.I)
    names = [re.sub("^" + _TITLES_RE, "", w.group(1).strip(), flags=re.I) for w in (leave_who, fit_who) if w]
    names = [n for n in names if n]
    sig = re.search(r"thumb\s+impression\s+(.+?)(?=\s+To\s+be\s+filled|$)", text, re.I)
    name = names[0] if names else (sig.group(1) if sig and len(sig.group(1).split()) <= 4 else None)
    put("patient_name", name, "Patient name")
    put("illness", illness.group(1) if illness else None, "Suffering from")
    put("absence", absence.group(1) if absence else None, "Leave recommended")
    put("leave_from", start.group(1) if start else None, "Leave from", "date")
    leave = bool(illness and illness.group(1).strip() or absence and absence.group(1).strip())
    fit = bool(fit_who and fit_who.group(1).strip())
    if leave or fit:
        p.put("certificate_type", "Leave and fitness" if leave and fit else "Leave" if leave else "Fitness", 0.9,
              "Certificate for")
        p.put("fit_to_join", "Yes" if fit else "No", 0.9, "Fit to join duty")
    m = re.search(r"\bPlace\s*[:;]?\s*([A-Z][A-Za-z ]{2,30}?)(?=\s+Signature|\s+Date|$)", text)
    if m:
        put("place", m.group(1), "Place")
    # the printed letterhead ("| Reg. No. MMC 2009/04/1123") reads more reliably than the handwritten one below
    m = re.search(r"\bReg\.\s*No\.?\s*[:;]?\s*([A-Z]{2,6}[\s/-]*\d[\d/-]*(?:\s\d[\d/-]*)?)", text) or \
        re.search(r"Registration\s+No\.?\s*[:;]?\s*([A-Z]{2,6}[\s/-]*[\d/ -]{3,})", text)
    if m:
        put("registration_no", " ".join(m.group(1).split()), "Doctor's registration no.")
    m = re.search(r"Medical\s+Council\s+of\s+(?!India)([A-Z][A-Za-z ]{2,25}?)\s+State", text)
    if m:
        put("council", m.group(1), "Medical council")
    return p


# ---- vaccination card (MoHFW / MWCD Mother and Child Protection card, 2018) --------------------------------
MCP_LABELS = {"Mother's name": "mother_name", "Father's name": "father_name", "Address": "address",
              "Mobile Number Mother": "mother_mobile", "Father": "father_mobile", "MCTS/RCH ID": "rch_id",
              "Bank & Branch Name": "bank", "Account No. & IFSC Code": "account_ifsc",
              "Date of last menstrual period": "lmp", "Expected date of delivery": "edd",
              "No. of pregnancies / previous live births": "pregnancies", "Last delivery conducted at": "last_delivery",
              "Current delivery": "current_delivery", "Child's Name": "child_name", "Date of Birth": "dob",
              "Birth Weight": "birth_weight", "Birth Registration No.": "birth_registration_no",
              "MCTS/RCH ID (Child)": "child_rch_id", "AWW No.": "aww_no", "Block/Village/Ward": "village",
              "ASHA": "asha", "ANM": "anm", "SHC / Clinic": "shc", "PHC / Town": "phc", "Hospital / FRU": "fru",
              "ANM Contact No.": "anm_contact", "Hospital Contact No.": "hospital_contact", "AWC Reg No.": "awc_reg_no",
              "Sub-center Reg. No.": "subcentre_reg_no", "Age": "mother_age", "Referred to": "referred_to",
              "Date": "_date"}  # keys starting with _ only end the value before them
VACCINES = ["OPV-0", "OPV-1", "OPV-2", "OPV-3", "OPV Booster", "Hep B", "BCG", "Penta-1", "Penta-2", "Penta-3",
            "Rota-1", "Rota-2", "Rota-3", "PCV-1", "PCV-2", "PCV booster", "IPV-1", "IPV-2", "MR-1", "MR-2", "JE-1",
            "JE-2", "Vitamin A-1", "Vitamin A-2", "DPT Booster-1", "DPT Booster-2", "TT", "Vit-A-3", "Vit-A-4",
            "Vit-A-5", "Vit-A-6", "Vit-A-7", "Vit-A-8", "Vit-A 9"]
_VAX_KEY = {re.sub(r"[^a-z0-9]", "", v.lower()): v for v in VACCINES}


def _inline_values(lines: list[Line], labels: dict[str, str]) -> dict[str, tuple[str, float, tuple]]:
    """Like key_values, for forms whose labels have no colon ("Mother's name Rekha Bora Age 21")."""
    order = sorted(labels, key=len, reverse=True)
    pats = [(lab, re.compile(r"(?<![A-Za-z])" + r"\s*".join(re.escape(w) for w in lab.split()) + r"(?![A-Za-z])\s*[:;]?",
                             re.I)) for lab in order]
    out: dict[str, tuple[str, float, tuple]] = {}
    for line in lines:
        text = line.text
        hits: list[tuple[int, int, str]] = []
        for lab, pat in pats:
            for m in pat.finditer(text):
                if not any(not (m.end() <= a or m.start() >= b) for a, b, _ in hits):
                    hits.append((m.start(), m.end(), lab))
        hits.sort()
        for i, (a, b, lab) in enumerate(hits):
            val = text[b:hits[i + 1][0] if i + 1 < len(hits) else len(text)].strip(" :;|-")
            if val and labels[lab] not in out and not labels[lab].startswith("_"):
                out[labels[lab]] = (val, line.conf, line.box)
    return out


def _card_date(raw: str) -> tuple[str, bool]:
    """MCP card dates: dd/mm/yy, or mm/dd/yyyy as the printed caption asks. Returned as DD/MM/YYYY."""
    d = re.sub(r"[^\d/.-]", "", raw.translate(DIGIT_FIX))
    parts = [x for x in re.split(r"[/.-]", d) if x]
    if len(parts) != 3:
        digits = re.sub(r"\D", "", d)
        parts = [digits[:2], digits[2:4], digits[4:]] if len(digits) in (6, 8) else parts
    if len(parts) == 3 and len(parts[2]) == 4:
        if not parts[2].startswith(("19", "20")) and parts[2][1] == "0":
            parts[2] = "2" + parts[2][1:]  # a handwritten 2 read as 7 or 3: "7024" is 2024
        return check("date_mdy", "/".join(parts))
    return check("date", "/".join(parts)) if len(parts) == 3 else (raw, False)


def _vaccinations(page: OcrPage) -> tuple[list[dict], list[dict]]:
    """The immunisation pages are a grid: each vaccine's name, with the date it was given written in the cell to
    its right. Names are found word by word (two-line names like 'Vitamin / A-1' are joined), and each name takes
    the date written to its right on the same row, before the next name. Names in the "Missed dose tracking" table
    (year 2) carry the date the dose was missed: they are returned separately as (given, missed)."""
    words = [w for l in page.lines for w in l.words if w.text.strip()]
    missed_head = next((w for i, w in enumerate(words) if w.text.upper() == "MISSED" and i + 1 < len(words)
                        and words[i + 1].text.upper().startswith("DOSE")), None)
    labels = []
    used: set[int] = set()
    for i, w in enumerate(words):
        if i in used:
            continue
        key = re.sub(r"[^a-z0-9]", "", w.text.lower())
        below = [j for j, x in enumerate(words) if j != i and j not in used and abs(x.box[0] - w.box[0]) < 25
                 and 0 < x.box[1] - w.box[1] < 2.2 * (w.box[3] - w.box[1])]
        nxt = [i + 1] if i + 1 < len(words) and i + 1 not in used and -3 <= words[i + 1].box[0] - w.box[2] < 2 * (
            w.box[3] - w.box[1]) else []  # "Hep B" on one line
        two = next((j for j in nxt + below
                    if re.sub(r"[^a-z0-9]", "", (w.text + words[j].text).lower()) in _VAX_KEY), None)
        if two is not None:
            labels.append((_VAX_KEY[re.sub(r"[^a-z0-9]", "", (w.text + words[two].text).lower())], w, words[two]))
            used |= {i, two}
        elif key in _VAX_KEY and not (key == "opv" or key == "pcv" or key == "dpt" or key == "vitamin"):
            labels.append((_VAX_KEY[key], w, w))
            used.add(i)
        elif key == "vita9" or (key == "vita" and i + 1 < len(words) and words[i + 1].text.strip() == "9"):
            labels.append(("Vit-A 9", w, w))
            used.add(i)
    out, missed = [], []
    for name, first, last in labels:
        h = first.box[3] - first.box[1]
        y0, y1 = first.box[1] - h, last.box[3] + 2.5 * h
        right = [l for _, l, _ in labels if l is not first and l.box[0] > first.box[2] and y0 < (l.box[1] + l.box[3]) / 2 < y1]
        x1 = min((l.box[0] for l in right), default=first.box[2] + 32 * h)
        zone = [w for w in words if first.box[2] - 2 < w.box[0] < x1 and y0 < (w.box[1] + w.box[3]) / 2 < y1]
        units = [w for w in zone if re.match(r"(?:years?|months?)\b", w.text, re.I)]
        cand = [w for w in zone if re.search(r"\d", w.text)
                and not re.search(r"years?|month|kg|hrs?\b|hours?", w.text, re.I)
                # a child's age ("2.5 years") printed before the date, not part of it
                and not any(abs((u.box[1] + u.box[3]) - (w.box[1] + w.box[3])) / 2 < h
                            and -2 <= u.box[0] - w.box[2] < 1.5 * h for u in units)]
        # reading order: words grouped into lines (handwriting wanders up and down), then left to right
        cand.sort(key=lambda w: (w.box[1] + w.box[3]) / 2)
        rows_: list[list] = []
        for w in cand:
            cy = (w.box[1] + w.box[3]) / 2
            if rows_ and cy - (rows_[-1][0].box[1] + rows_[-1][0].box[3]) / 2 < 1.5 * h:
                rows_[-1].append(w)
            else:
                rows_.append([w])
        cand = [w for r in rows_ for w in sorted(r, key=lambda w: w.box[0])]
        full = [w for w in cand if re.search(r"\d{1,2}\s*[/.-]\s*\d{1,2}\s*[/.-]\s*\d{2,4}", w.text)]
        if full:  # a whole date in one word; otherwise its parts were read as separate words
            cand = full[:1]
        # the date's words, until three groups of digits ("04 / 11 / 23" is five words)
        take, groups = [], 0
        for w in cand[:6]:
            take.append(w)
            groups += len(re.findall(r"\d+", w.text.translate(DIGIT_FIX)))
            if groups >= 3:
                break
        cand = take
        raw = " ".join(w.text for w in cand)
        if not raw:
            continue
        value, ok = _card_date(raw)
        if ok:
            box = [min(w.box[0] for w in cand), min(w.box[1] for w in cand),
                   max(w.box[2] for w in cand), max(w.box[3] for w in cand)]
            row = {"vaccine": name, "date": value, "conf": round(sum(w.conf for w in cand) / len(cand), 3),
                   "box": [round(v) for v in box]}
            # the heading is centred over its table, so the table starts a little left of it
            in_missed = missed_head is not None and first.box[0] >= missed_head.box[0] - 0.08 * page.width and \
                first.box[1] > missed_head.box[1]
            (missed if in_missed else out).append(row)
    return out, missed


def parse_vaccination_card(page: OcrPage) -> Parsed:
    p = Parsed("vaccination_card")
    ls = _lines(page)
    upper = page.text.upper()
    if re.search(r"FAMILY\s+IDENTIFICATION|MOTHER'?S\s+NAME|BIRTH\s+RECORD", upper):
        p.put("card_page", "Identification", 1.0, "Card page")
        dates = {"lmp", "edd", "dob"}
        for k, (v, c, b) in _inline_values(ls, MCP_LABELS).items():
            if k in dates:
                value, ok = _card_date(v)
                p.put(k, value if ok else v, c if ok else c * 0.45, k.replace("_", " ").upper() if k != "dob"
                      else "Date of birth", b)
            elif k == "account_ifsc":
                toks = v.split()
                if toks:
                    p.put("account_no", re.sub(r"\D", "", toks[0].translate(DIGIT_FIX)), c, "Account no.", b)
                if len(toks) > 1:
                    p.put("ifsc", toks[-1].upper(), c, "IFSC code", b)
            else:
                if k in ("mother_mobile", "father_mobile", "anm_contact", "rch_id", "child_rch_id"):
                    v = re.sub(r"\D", "", v.split()[0].translate(DIGIT_FIX)) if v.split() else v
                p.put(k, v, c, k.replace("_", " ").capitalize(), b)
        return p
    year = 2 if re.search(r"16\s*-\s*24\s*MONTHS|VITAMIN\s+A\b|MISSED\s+DOSE", upper) else 1
    p.put("card_page", f"Immunisation, year {year}", 1.0, "Card page")
    vax, missed = _vaccinations(page)
    p.tables["vaccinations"] = vax
    p.tables["missed_doses"] = missed
    if vax:
        p.put("vaccines_given", "; ".join(f"{v['vaccine']} {v['date']}" for v in vax),
              min(v["conf"] for v in vax), "Vaccines given",
              [min(v["box"][0] for v in vax), min(v["box"][1] for v in vax),
               max(v["box"][2] for v in vax), max(v["box"][3] for v in vax)])
    return p


PARSERS = {"prescription": parse_prescription, "lab_report": parse_lab, "discharge_summary": parse_discharge,
           "hospital_bill": parse_bill, "payment_receipt": parse_receipt, "claim_form": parse_claim_form,
           "policy_schedule": parse_policy, "intake": parse_intake, "medical_certificate": parse_certificate,
           "vaccination_card": parse_vaccination_card}
