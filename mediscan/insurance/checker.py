"""Insurance claim validation and reliability scoring (UC-03 in the report).

Input: the documents attached to one claim, as extracted (doc_type + fields + tables), plus bill numbers
and file hashes already used by other claims. Output: every check with pass / warn / fail, the evidence
(document + field + box on the scan), a 0-100 reliability score in four parts, the estimated admissible
amount with each deduction, and the state the claim should move to.

    documents 30  - required documents present for the claim type
    consistency 30 - identity, dates, diagnosis, bill arithmetic, billed drugs vs prescriptions
    extraction 20  - OCR confidence of the fields the decision depends on
    policy 20      - policy in force, waiting periods, exclusions, room-rent cap, sum insured, duplicates

Decision support only: the reviewer makes the decision; the score says how much checking it needs.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import asdict, dataclass, field

from rapidfuzz import fuzz

from .rules import (DOC_LABELS, EXCLUDED_ICD, INITIAL_WAITING_DAYS, NON_PAYABLE, PED_WAITING_MONTHS, POST_HOSP_DAYS,
                    PRE_HOSP_DAYS, REQUIRED_DOCS, ROOM_CATEGORIES, SPECIFIC_WAITING, SUPPORTING_DOCS)

REVIEW_THRESHOLD = 70
KEY_FIELDS = {"claim_form": ["policy_no", "patient_name", "admission_date", "discharge_date", "diagnosis", "claimed_amount"],
              "hospital_bill": ["bill_no", "patient_name", "gross_total", "admission_date", "discharge_date"],
              "discharge_summary": ["patient_name", "admission_date", "discharge_date", "primary_diagnosis"],
              "policy_schedule": ["policy_no", "insured_name", "sum_insured", "period_start", "period_end", "inception"],
              "payment_receipt": ["amount", "bill_no"]}
PED_ICD = {"Type 2 Diabetes Mellitus": "E11", "Essential Hypertension": "I10", "Coronary Artery Disease": "I25",
           "Heart Failure with reduced EF": "I50", "Bronchial Asthma": "J45", "Hypothyroidism": "E03",
           "Atrial Fibrillation": "I48", "Dyslipidemia": "E78", "Gout": "M10", "Gastro-oesophageal Reflux Disease": "K21"}
PED_RELATED = {"I10": ["I21", "I25", "I50", "I63"], "E11": ["E11", "H25", "N18"], "I25": ["I21", "I25"],
               "I50": ["I50"], "J45": ["J45"], "I48": ["I48", "I63"]}


@dataclass
class Check:
    id: str
    category: str  # documents | consistency | extraction | policy
    status: str  # pass | warn | fail
    title: str
    detail: str
    evidence: list[dict] = field(default_factory=list)
    hard: bool = False  # a failure that blocks approval whatever the score


def parse_date(v) -> dt.date | None:
    if not v:
        return None
    if isinstance(v, dt.date):
        return v
    m = re.search(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})", str(v))
    if m:
        try:
            return dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        except ValueError:
            return None
    try:
        return dt.date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def num(v) -> float | None:
    if isinstance(v, (int, float)):
        return float(v)
    m = re.search(r"\d[\d,]*(?:\.\d+)?", str(v or ""))
    return float(m.group(0).replace(",", "")) if m else None


def inr(x: float) -> str:
    s = f"{x:,.0f}"
    # Indian grouping: 12,34,567
    n = f"{int(round(x))}"
    if len(n) > 3:
        head, tail = n[:-3], n[-3:]
        head = re.sub(r"(\d)(?=(\d{2})+$)", r"\1,", head)
        s = f"{head},{tail}"
    return f"₹{s}"


class ClaimDocs:
    """Index of a claim's documents by type, with helpers that also return evidence pointers."""

    def __init__(self, documents: list[dict]):
        self.docs = documents
        self.by_type: dict[str, list[dict]] = {}
        for d in documents:
            self.by_type.setdefault(d["doc_type"], []).append(d)

    def first(self, t: str) -> dict | None:
        return (self.by_type.get(t) or [None])[0]

    def _with(self, t: str, key: str) -> dict | None:
        """The first document of type t that has a value for key: the IRDAI claim form is two pages (Part A
        from the insured, Part B from the hospital), and the diagnosis is only on Part B."""
        for d in self.by_type.get(t, []):
            if d.get("fields", {}).get(key, {}).get("value") not in (None, ""):
                return d
        return self.first(t)

    def val(self, t: str, key: str):
        d = self._with(t, key)
        return (d or {}).get("fields", {}).get(key, {}).get("value") if d else None

    def ev(self, t: str, key: str) -> dict | None:
        d = self._with(t, key)
        if not d:
            return None
        f = d.get("fields", {}).get(key, {})
        return {"document_id": d.get("id"), "doc_type": t, "field": key, "value": f.get("value"), "box": f.get("box"),
                "label": f.get("label", key)}


def check_claim(documents: list[dict], claim_type: str = "reimbursement", other_bill_nos: set[str] | None = None,
                other_hashes: set[str] | None = None, prior_paid: float = 0.0, today: dt.date | None = None) -> dict:
    c = ClaimDocs(documents)
    checks: list[Check] = []
    E = lambda *pairs: [e for e in (c.ev(t, k) for t, k in pairs) if e]  # noqa: E731

    # ---- 1. documents ------------------------------------------------------------------------------
    required = REQUIRED_DOCS[claim_type]
    present = [t for t in required if t in c.by_type]
    missing = [t for t in required if t not in c.by_type]
    for t in missing:
        checks.append(Check(f"doc_{t}", "documents", "fail", f"{DOC_LABELS[t]} missing",
                            f"A {claim_type} claim needs the {DOC_LABELS[t].lower()}. The claim stays incomplete until it is uploaded."))
    if not missing:
        checks.append(Check("docs_complete", "documents", "pass", "All required documents attached",
                            ", ".join(DOC_LABELS[t] for t in required)))
    for t in SUPPORTING_DOCS:
        if t not in c.by_type:
            checks.append(Check(f"doc_{t}", "documents", "warn", f"No {DOC_LABELS[t].lower()}",
                                "Not mandatory, but supports the billed investigations / medicines."))
    doc_score = 30 * len(present) / len(required) - 2 * sum(1 for t in SUPPORTING_DOCS if t not in c.by_type)

    # ---- 2. consistency ----------------------------------------------------------------------------
    cons_penalty = 0.0

    def add(points: float, ok: str, check: Check) -> None:
        """A failed consistency check costs twice its weight, a warning half of it."""
        nonlocal cons_penalty
        cons_penalty += 0 if ok == "pass" else points * 0.5 if ok == "warn" else points * 2
        checks.append(check)

    names = [(t, k, c.val(t, k)) for t, k in (("policy_schedule", "insured_name"), ("claim_form", "patient_name"),
                                              ("discharge_summary", "patient_name"), ("hospital_bill", "patient_name"),
                                              ("payment_receipt", "received_from")) if c.val(t, k)]
    if len(names) >= 2:
        ref = names[0][2]
        worst = min(fuzz.token_sort_ratio(str(ref).lower(), str(n).lower()) for _, _, n in names)
        odd = [(t, k, n) for t, k, n in names if fuzz.token_sort_ratio(str(ref).lower(), str(n).lower()) < 97]
        st = "pass" if worst >= 97 else "warn" if worst >= 88 else "fail"
        detail = "Same name on every document." if st == "pass" else \
            "Differs: " + "; ".join(f"{DOC_LABELS.get(t, t)} has '{n}'" for t, _, n in odd) + f" (policy: '{ref}')."
        add(8, st, Check("name_match", "consistency", st, "Patient name matches across documents" if st == "pass"
                         else "Patient name does not match", detail, E(*[(t, k) for t, k, _ in names])))

    adm = parse_date(c.val("discharge_summary", "admission_date") or c.val("hospital_bill", "admission_date"))
    dis = parse_date(c.val("discharge_summary", "discharge_date") or c.val("hospital_bill", "discharge_date"))
    pairs = [("claim_form", "admission_date"), ("hospital_bill", "admission_date"), ("discharge_summary", "admission_date"),
             ("claim_form", "discharge_date"), ("hospital_bill", "discharge_date"), ("discharge_summary", "discharge_date")]
    got = {(t, k): parse_date(c.val(t, k)) for t, k in pairs if c.val(t, k)}
    bad = [(t, k, v) for (t, k), v in got.items() if v and v != (adm if "admission" in k else dis)]
    st = "pass" if not bad else "fail"
    add(6, st, Check("dates_match", "consistency", st, "Admission and discharge dates agree" if st == "pass"
                     else "Admission / discharge dates disagree",
                     f"Admitted {adm:%d %b %Y}, discharged {dis:%d %b %Y}." if adm and dis and st == "pass" else
                     "; ".join(f"{DOC_LABELS.get(t, t)} {k.replace('_', ' ')} {v:%d/%m/%Y}" for t, k, v in bad),
                     E(*[p for p in pairs if p in got])))

    if adm and dis:
        lo, hi = adm - dt.timedelta(days=PRE_HOSP_DAYS), dis + dt.timedelta(days=POST_HOSP_DAYS)
        outside = []
        for t, key in (("lab_report", "date"), ("prescription", "date")):
            for d in c.by_type.get(t, []):
                v = parse_date(d["fields"].get(key, {}).get("value"))
                if v and not lo <= v <= hi:
                    outside.append((d, t, v))
        st = "pass" if not outside else "fail"
        add(4, st, Check("window", "consistency", st, "Supporting documents fall in the claim window" if st == "pass"
                         else "Document dated outside the claim window",
                         f"Allowed {lo:%d/%m/%Y} to {hi:%d/%m/%Y} ({PRE_HOSP_DAYS} days pre, {POST_HOSP_DAYS} days post)."
                         + ("" if st == "pass" else " Outside: " + "; ".join(f"{DOC_LABELS[t]} dated {v:%d/%m/%Y}" for _, t, v in outside)),
                         [{"document_id": d.get("id"), "doc_type": t, "field": "date", "value": f"{v:%d/%m/%Y}",
                           "box": d["fields"].get("date", {}).get("box")} for d, t, v in outside]))

    cdiag, ddiag = c.val("claim_form", "diagnosis"), c.val("discharge_summary", "primary_diagnosis")
    if cdiag and ddiag:
        r = fuzz.token_set_ratio(str(cdiag).lower(), str(ddiag).lower())
        st = "pass" if r >= 90 else "warn" if r >= 70 else "fail"
        add(6, st, Check("diagnosis_match", "consistency", st, "Claimed diagnosis matches discharge summary" if st == "pass"
                         else "Claimed diagnosis differs from discharge summary",
                         f"Claim form: '{cdiag}'. Discharge summary: '{ddiag}'.",
                         E(("claim_form", "diagnosis"), ("discharge_summary", "primary_diagnosis"))))

    bill = c.first("hospital_bill")
    items = (bill or {}).get("tables", {}).get("items", [])
    gross = num(c.val("hospital_bill", "gross_total"))
    snos = [i.get("sno") for i in items if i.get("sno")]
    # serial numbers far beyond the row count are misreads (13 read as 43); ignore them
    snos = [s for s in snos if s <= len(items) + 5]
    expected_rows = max(snos) if snos else len(items)
    unread_rows = max(0, expected_rows - len(items)) if snos else 0
    if bill and items and unread_rows:
        checks.append(Check("bill_rows_unread", "extraction", "warn", f"{unread_rows} bill row(s) could not be read",
                            f"Read {len(items)} of {expected_rows} numbered rows; the total check is skipped - verify the "
                            f"bill on the scan.", E(("hospital_bill", "gross_total"))))
    elif bill and items:
        total = round(sum(i.get("amount") or 0 for i in items), 2)
        bad_rows = [i for i in items if i.get("maths_ok") is False]
        diff = (gross or 0) - total
        if bad_rows and abs(diff) >= 1:
            # a row whose qty x rate != amount is usually an OCR misread of one of the three numbers:
            # if using qty x rate for those rows makes the total add up, the bill itself is fine
            alt = round(sum((i["qty"] * i["rate"]) if i in bad_rows and i.get("rate") else (i.get("amount") or 0)
                            for i in items), 2)
            if abs((gross or 0) - alt) < 1:
                total, diff = alt, 0.0
                checks.append(Check("bill_rows_misread", "extraction", "warn",
                                    f"{len(bad_rows)} bill row(s) misread and repaired",
                                    "Qty x rate gave the amount that makes the bill total add up: " +
                                    ", ".join(i["item"] for i in bad_rows) + ". Check on the scan.",
                                    [{"document_id": bill.get("id"), "doc_type": "hospital_bill", "field": "item",
                                      "value": i["item"], "box": i.get("box")} for i in bad_rows]))
                bad_rows = []
        if abs(diff) < 1 and bad_rows:
            # the total adds up from the amounts, so the bill is consistent; a row whose qty x rate differs is a
            # misread quantity (qty is the smallest, hardest-to-read number on the line)
            bad_rows = []
        st = "pass" if abs(diff) < 1 else "fail"
        detail = f"Line items add up to {inr(total)}; bill total {inr(gross or 0)}."
        if abs(diff) >= 1:
            detail += f" Difference {inr(abs(diff))} {'not itemised' if diff > 0 else 'missing from total'}."
        if bad_rows:
            detail += f" {len(bad_rows)} row(s) where qty x rate != amount."
        add(5, st, Check("bill_maths", "consistency", st, "Bill arithmetic is correct" if st == "pass"
                         else "Bill total does not match its line items", detail,
                         E(("hospital_bill", "gross_total")) + [{"document_id": bill.get("id"), "doc_type": "hospital_bill",
                                                                  "field": "item", "value": i["item"], "box": i.get("box")}
                                                                 for i in bad_rows]))
    claimed = num(c.val("claim_form", "claimed_amount"))
    billed_b = num(c.val("claim_form", "billed_amount")) or gross
    if claimed is not None and billed_b:
        st = "pass" if claimed <= billed_b + 1 else "fail"
        add(3, st, Check("claimed_vs_billed", "consistency", st, "Claimed amount within hospital bill" if st == "pass"
                         else "Claimed amount exceeds the hospital bill",
                         f"Claimed {inr(claimed)}; billed {inr(billed_b)}.", E(("claim_form", "claimed_amount"), ("hospital_bill", "gross_total"))))
    rec = num(c.val("payment_receipt", "amount"))
    adv = num(c.val("hospital_bill", "advance")) or 0
    if rec is not None and gross:
        st = "pass" if abs(rec + adv - gross) < 1 else "warn"
        add(2, st, Check("receipt_amount", "consistency", st, "Receipt matches the amount due" if st == "pass"
                         else "Receipt amount does not settle the bill",
                         f"Paid {inr(rec)} + advance {inr(adv)} vs bill {inr(gross)}.",
                         E(("payment_receipt", "amount"), ("hospital_bill", "gross_total"))))
    rbill, bbill = c.val("payment_receipt", "bill_no"), c.val("hospital_bill", "bill_no")
    if rbill and bbill:
        st = "pass" if str(rbill).strip() == str(bbill).strip() else "fail"
        add(2, st, Check("receipt_bill_no", "consistency", st, "Receipt refers to this bill" if st == "pass"
                         else "Receipt is for a different bill", f"Receipt: {rbill}; bill: {bbill}.",
                         E(("payment_receipt", "bill_no"), ("hospital_bill", "bill_no"))))

    if items:
        prescribed = set()
        for t in ("discharge_summary", "prescription"):
            for d in c.by_type.get(t, []):
                prescribed |= {m.get("brand", "").lower() for m in d.get("tables", {}).get("medications", [])}
        oral = [i for i in items if re.match(r"^(tab|cap|syp)\.?\s", i["item"], re.I)]
        unsupported = [i for i in oral if not any(p and p in i["item"].lower() for p in prescribed)]
        st = "pass" if not unsupported else "warn"
        add(4, st, Check("drugs_supported", "consistency", st, "Billed medicines are prescribed" if st == "pass"
                         else "Billed medicine not found in any prescription",
                         f"{len(oral)} oral medicines billed; all appear in the discharge summary or prescriptions." if st == "pass"
                         else "Not prescribed: " + ", ".join(i["item"] for i in unsupported) + ".",
                         [{"document_id": bill.get("id"), "doc_type": "hospital_bill", "field": "item", "value": i["item"],
                           "box": i.get("box")} for i in unsupported]))
    cons_score = 30 - cons_penalty

    # ---- 3. extraction confidence ------------------------------------------------------------------
    confs, low = [], []
    for t, keys in KEY_FIELDS.items():
        for d in c.by_type.get(t, []):
            for k in keys:
                f = d.get("fields", {}).get(k)
                if f and f.get("value") not in (None, ""):
                    cf = 1.0 if f.get("status") in ("accepted", "corrected") else float(f.get("conf", 0))
                    confs.append(cf)
                    if cf < 0.8:
                        low.append({"document_id": d.get("id"), "doc_type": t, "field": k, "value": f.get("value"),
                                    "box": f.get("box"), "label": f.get("label", k)})
    mean = sum(confs) / len(confs) if confs else 0.0
    ext_score = 20 * mean - 1.5 * len(low) - 2 * unread_rows
    checks.append(Check("extraction", "extraction", "pass" if not low else "warn",
                        "Key fields read with high confidence" if not low else f"{len(low)} key field(s) read with low confidence",
                        f"Mean confidence of {len(confs)} key fields: {mean:.0%}." +
                        ("" if not low else " Check: " + ", ".join(f"{DOC_LABELS.get(e['doc_type'], e['doc_type'])} {e['label']}" for e in low[:6])),
                        low))

    # ---- 4. policy -------------------------------------------------------------------------------
    pol_pts = 20.0
    start, end = parse_date(c.val("policy_schedule", "period_start")), parse_date(c.val("policy_schedule", "period_end"))
    inception = parse_date(c.val("policy_schedule", "inception")) or start
    icd = str(c.val("claim_form", "icd10") or "").upper()
    deny_reason = None
    if adm and start and end:
        ok = start <= adm <= end
        if not ok:
            pol_pts -= 20
            deny_reason = "policy not in force on the admission date"
        checks.append(Check("policy_active", "policy", "pass" if ok else "fail",
                            "Policy in force on admission date" if ok else "Policy was not in force on the admission date",
                            f"Policy period {start:%d/%m/%Y} to {end:%d/%m/%Y}; admitted {adm:%d/%m/%Y}.",
                            E(("policy_schedule", "period"), ("discharge_summary", "admission_date")), hard=not ok))
    if adm and inception:
        days = (adm - inception).days
        if days < INITIAL_WAITING_DAYS:
            pol_pts -= 20
            deny_reason = deny_reason or "initial 30-day waiting period"
            checks.append(Check("initial_waiting", "policy", "fail", "Within the initial 30-day waiting period",
                                f"Policy incepted {inception:%d/%m/%Y}, admitted {days} days later.",
                                E(("policy_schedule", "inception")), hard=True))
        spec = next(((code, name, months) for code, (name, months) in SPECIFIC_WAITING.items() if icd.startswith(code)), None)
        if spec:
            ok = days >= spec[2] * 30.4
            if not ok:
                pol_pts -= 20
                deny_reason = deny_reason or f"{spec[1].lower()} waiting period"
            checks.append(Check("specific_waiting", "policy", "pass" if ok else "fail",
                                f"{spec[1]}: {spec[2]}-month waiting period {'completed' if ok else 'not completed'}",
                                f"ICD-10 {icd}; policy incepted {inception:%d/%m/%Y}, {days // 30} months before admission.",
                                E(("claim_form", "icd10"), ("policy_schedule", "inception")), hard=not ok))
        ped = c.val("policy_schedule", "ped") or []
        related = {r for p in ped for r in PED_RELATED.get(PED_ICD.get(p, ""), [])}
        if any(icd.startswith(r) for r in related) and days < PED_WAITING_MONTHS * 30.4:
            pol_pts -= 15
            deny_reason = deny_reason or "pre-existing disease waiting period"
            checks.append(Check("ped_waiting", "policy", "fail", "Related to a declared pre-existing disease within 36 months",
                                f"Declared: {', '.join(ped)}. Policy age {days // 30} months.", E(("policy_schedule", "ped")), hard=True))
    excl = next((name for code, name in EXCLUDED_ICD.items() if icd.startswith(code)), None)
    if excl:
        pol_pts -= 20
        deny_reason = deny_reason or f"excluded treatment ({excl})"
        checks.append(Check("exclusion", "policy", "fail", f"Excluded treatment: {excl}", f"ICD-10 {icd}.",
                            E(("claim_form", "icd10")), hard=True))

    # room rent
    room_rate, room_item = None, None
    for i in items:
        m = re.search(r"x\s*([\d,]+)\)", i["item"])
        if any(r.lower() in i["item"].lower() for r in ROOM_CATEGORIES) or "room" in i["item"].lower():
            room_item = i
            room_rate = num(m.group(1)) if m else i.get("rate")
            break
    rr_text = str(c.val("policy_schedule", "room_rent") or "")
    si = num(c.val("policy_schedule", "sum_insured")) or 0
    cap = si / 100 if rr_text.startswith("1%") else ROOM_CATEGORIES.get(rr_text.strip()) if rr_text else None
    ratio = 1.0
    if room_rate and cap:
        ok = room_rate <= cap + 1
        ratio = 1.0 if ok else cap / room_rate
        if not ok:
            pol_pts -= 4
        checks.append(Check("room_rent", "policy", "pass" if ok else "warn",
                            "Room rent within policy limit" if ok else "Room rent above the policy limit",
                            f"Room {inr(room_rate)}/day; limit {inr(cap)}/day ({rr_text})." +
                            ("" if ok else f" Associated charges are paid proportionately ({ratio:.0%})."),
                            E(("policy_schedule", "room_rent")) + ([{"document_id": bill.get("id"), "doc_type": "hospital_bill",
                                                                     "field": "item", "value": room_item["item"], "box": room_item.get("box")}]
                                                                   if room_item else [])))
    # duplicates
    if bbill and other_bill_nos and str(bbill).strip() in other_bill_nos:
        pol_pts -= 20
        deny_reason = deny_reason or "bill already claimed"
        checks.append(Check("duplicate_bill", "policy", "fail", "Bill number already used in another claim",
                            f"Bill {bbill} appears on an earlier claim.", E(("hospital_bill", "bill_no")), hard=True))
    dup_files = [d for d in documents if other_hashes and d.get("sha256") in other_hashes]
    if dup_files:
        pol_pts -= 10
        checks.append(Check("duplicate_file", "policy", "fail", "Same file submitted in another claim",
                            ", ".join(d.get("title", d["doc_type"]) for d in dup_files),
                            [{"document_id": d.get("id"), "doc_type": d["doc_type"]} for d in dup_files], hard=True))
    pnos = [(t, c.val(t, "policy_no")) for t in ("policy_schedule", "claim_form") if c.val(t, "policy_no")]
    if len(pnos) == 2:
        ok = str(pnos[0][1]).replace(" ", "").upper() == str(pnos[1][1]).replace(" ", "").upper()
        if not ok:
            pol_pts -= 6
        checks.append(Check("policy_no", "policy", "pass" if ok else "fail", "Policy number matches the schedule" if ok
                            else "Policy number on claim form differs from the schedule",
                            f"Claim form {pnos[1][1]}; schedule {pnos[0][1]}.", E(("claim_form", "policy_no"), ("policy_schedule", "policy_no"))))
    pol_score = max(0.0, pol_pts)

    # ---- admissible amount ---------------------------------------------------------------------------
    lines = []
    base = gross or (sum(i.get("amount") or 0 for i in items) if items else claimed or 0)
    lines.append({"label": "Hospital bill (gross)", "amount": base})
    nonpay = [i for i in items if any(k in i["item"].lower() for k in NON_PAYABLE)]
    np_total = sum(i.get("amount") or 0 for i in nonpay)
    if np_total:
        lines.append({"label": "Non-payable items (IRDAI list): " + ", ".join(i["item"] for i in nonpay), "amount": -np_total})
        checks.append(Check("non_payable", "policy", "warn", f"{len(nonpay)} non-payable item(s) on the bill",
                            "Deducted as per IRDAI's list of non-medical items: " + ", ".join(i["item"] for i in nonpay) + ".",
                            [{"document_id": bill.get("id"), "doc_type": "hospital_bill", "field": "item", "value": i["item"],
                              "box": i.get("box")} for i in nonpay]))
    if ratio < 1:
        assoc = [i for i in items if i not in nonpay and not re.match(r"^(tab|cap|inj|iv|syp)\b", i["item"], re.I)
                 and "stent" not in i["item"].lower() and "iol" not in i["item"].lower()]
        excess_room = (room_rate - cap) * (room_item["qty"] if room_item else 1)
        assoc_other = sum(i.get("amount") or 0 for i in assoc if i is not room_item)
        ded = excess_room + assoc_other * (1 - ratio)
        lines.append({"label": f"Room rent above limit + proportionate deduction ({1 - ratio:.0%} of associated charges)",
                      "amount": -round(ded, 2)})
    unsupported_amt = sum(i.get("amount") or 0 for i in items if any(e.get("value") == i["item"] for ch in checks
                                                                      if ch.id == "drugs_supported" for e in ch.evidence))
    if unsupported_amt:
        lines.append({"label": "Medicines not supported by a prescription", "amount": -unsupported_amt})
    subtotal = sum(l["amount"] for l in lines)
    if claimed is not None and claimed < subtotal:
        lines.append({"label": "Limited to amount claimed", "amount": claimed - subtotal})
        subtotal = claimed
    copay = int(num(c.val("policy_schedule", "copay")) or 0)
    if copay:
        lines.append({"label": f"Co-payment {copay}%", "amount": -round(subtotal * copay / 100, 2)})
        subtotal *= 1 - copay / 100
    if si and subtotal > si - prior_paid:
        lines.append({"label": "Limited to remaining sum insured", "amount": (si - prior_paid) - subtotal})
        subtotal = si - prior_paid
    if deny_reason:
        lines.append({"label": f"Not payable: {deny_reason}", "amount": -subtotal})
        subtotal = 0.0

    # ---- score + state ------------------------------------------------------------------------------
    parts = {"documents": round(max(0, min(30, doc_score)), 1), "consistency": round(max(0, min(30, cons_score)), 1),
             "extraction": round(max(0, min(20, ext_score)), 1), "policy": round(max(0, min(20, pol_score)), 1)}
    score = round(sum(parts.values()))
    hard = [ch for ch in checks if ch.hard and ch.status == "fail"]
    fails = [ch for ch in checks if ch.status == "fail" and ch.category != "documents"]
    if missing:
        state, reason = "incomplete", "Missing: " + ", ".join(DOC_LABELS[t] for t in missing)
    elif hard or fails or score < REVIEW_THRESHOLD:
        state = "manual_review"
        reason = ("Blocking issue: " + hard[0].title) if hard else ("Failed check: " + fails[0].title) if fails \
            else f"Score {score} below {REVIEW_THRESHOLD}"
    else:
        state, reason = "ready", "All checks passed or minor; ready for reviewer decision"
    order = {"fail": 0, "warn": 1, "pass": 2}
    checks.sort(key=lambda ch: (order[ch.status], ["documents", "consistency", "policy", "extraction"].index(ch.category)))
    return {"score": score, "parts": parts, "state": state, "state_reason": reason,
            "checks": [asdict(ch) for ch in checks],
            "admissible": {"lines": [{**l, "amount": round(l["amount"], 2)} for l in lines],
                           "amount": round(max(0.0, subtotal), 2), "claimed": claimed, "billed": gross},
            "summary": {"patient": c.val("claim_form", "patient_name") or c.val("discharge_summary", "patient_name"),
                        "policy_no": c.val("policy_schedule", "policy_no") or c.val("claim_form", "policy_no"),
                        "insurer": c.val("policy_schedule", "insurer"), "diagnosis": ddiag or cdiag, "icd10": icd or None,
                        "admitted": adm.isoformat() if adm else None, "discharged": dis.isoformat() if dis else None,
                        "hospital": c.val("claim_form", "hospital"), "documents_attached": len(documents),
                        "documents_missing": [DOC_LABELS[t] for t in missing]}}
