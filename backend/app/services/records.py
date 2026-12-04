"""From extraction output to the database: field rows for review, patient matching, and - once a
clinician approves a document - the structured clinical records (medications, allergies, diagnoses,
labs, vitals) that the dashboard and the alert engine read."""
from __future__ import annotations

import datetime as dt
import re
from typing import Any

from rapidfuzz import fuzz
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..models import (CLINICAL_TYPES, Allergy, Diagnosis, DocType, Document, ExtractedField, FieldStatus, LabResult,
                      Medication, Patient, Vital)

NAME_KEYS = ["patient_name", "insured_name", "name", "child_name", "received_from"]
DOB_KEYS = ["dob"]
DATE_KEYS = {"prescription": "date", "lab_report": "date", "discharge_summary": "discharge_date",
             "hospital_bill": "bill_date", "payment_receipt": "date", "claim_form": "signed_on",
             "patient_encounter_form": "date_time", "encounter_form_child": "date", "intake": "signature_date",
             "policy_schedule": "period_start", "medical_certificate": "date"}


def parse_date(v: Any) -> dt.date | None:
    if not v:
        return None
    m = re.search(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})", str(v))
    if not m:
        return None
    try:
        return dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None


def value_of(doc: Document, key: str) -> Any:
    """Field value after review (a correction wins over the extracted value)."""
    for f in doc.fields:
        if f.key == key and f.status != FieldStatus.rejected:
            return f.value
    return None


def unchecked_fields(doc: Document, threshold: float) -> list[ExtractedField]:
    """Values read with confidence below the threshold that no one has accepted, corrected or rejected yet.
    Tick-box groups (read from pixels, shown separately on the review screen) are not counted."""
    ext = (doc.extraction or {}).get("fields", {})
    return [f for f in doc.fields if f.status == FieldStatus.pending and (f.confidence or 0) < threshold
            and "options" not in ext.get(f.key, {})]


def store_extraction(db: Session, doc: Document, result: dict, threshold: float) -> None:
    doc.extraction = result
    doc.doc_type = DocType(result["doc_type"]) if result["doc_type"] in DocType._value2member_map_ else DocType.unknown
    doc.ocr_engine = result.get("engine")
    doc.confidence = result.get("confidence")
    doc.ocr_ms = result.get("ms")
    doc.ocr_text = result.get("ocr_text") or "\n".join(" ".join(w[0] for w in l["words"]) for l in result.get("ocr", {}).get("lines", []))
    db.execute(delete(ExtractedField).where(ExtractedField.document_id == doc.id))
    low = 0
    for key, f in result["fields"].items():
        if f.get("value") in (None, "", []) and "options" not in f:
            continue
        conf = float(f.get("conf", 0))
        low += conf < threshold
        doc.fields.append(ExtractedField(key=key, label=f.get("label"), value=f.get("value"), box=f.get("box"),
                                         confidence=conf, source=f.get("source", "ocr"), status=FieldStatus.pending))
    doc.low_conf_fields = low
    key = DATE_KEYS.get(doc.doc_type.value)
    doc.document_date = parse_date(result["fields"].get(key, {}).get("value")) if key else None


def match_patient(db: Session, doc: Document) -> tuple[Patient | None, str]:
    """Name (fuzzy) + date of birth when the document has one; policy number / UHID as a fallback."""
    f = doc.extraction["fields"] if doc.extraction else {}
    name = next((f[k]["value"] for k in NAME_KEYS if f.get(k, {}).get("value")), None)
    if not name and f.get("first", {}).get("value"):
        name = f"{f['first']['value']} {f.get('last', {}).get('value', '')}".strip()
    if not name:
        return None, "no name on the document"
    dob = parse_date(f.get("dob", {}).get("value"))
    best, best_s = None, 0
    for p in db.scalars(select(Patient)):
        s = fuzz.token_sort_ratio(str(name).lower(), p.full_name.lower())
        if dob and p.dob:
            s += 10 if p.dob == dob.isoformat() else -25
        if s > best_s:
            best, best_s = p, s
    if best is not None and best_s >= 90:
        return best, f"matched on name{' + date of birth' if dob else ''} ({min(100, best_s)}%)"
    return None, f"no patient matches '{name}'"


def _vitals_from(doc: Document) -> list[tuple[str, str]]:
    f = {x.key: x.value for x in doc.fields if x.status != FieldStatus.rejected}
    out = []
    if doc.doc_type == DocType.prescription:
        for k, name in (("bp", "bp"), ("pulse", "pulse"), ("temp", "temp"), ("spo2", "spo2"), ("weight", "weight")):
            if f.get(k):
                out.append((name, str(f[k])))
    if doc.doc_type == DocType.patient_encounter_form:
        for k in ("bp", "pulse", "temp", "sao2", "rr", "glucose", "gcs"):
            for i in (3, 2, 1):  # latest reading on the form
                v = f.get(f"vitals.{k}.{i}")
                if v:
                    out.append((k, str(v)))
                    break
    return out


def apply_to_record(db: Session, doc: Document) -> None:
    """Writes the approved document into the patient's structured record (replacing what it wrote before)."""
    if doc.patient_id is None or doc.doc_type not in CLINICAL_TYPES:
        return
    pid, did = doc.patient_id, doc.id
    for model in (Medication, Allergy, Diagnosis, LabResult, Vital):
        db.execute(delete(model).where(model.document_id == did))
    ext = doc.extraction or {}
    tables = ext.get("tables", {})
    when = doc.document_date
    f = {x.key: x.value for x in doc.fields if x.status != FieldStatus.rejected}

    for m in tables.get("medications", []):
        db.add(Medication(patient_id=pid, document_id=did, name=m["name"], generic=m.get("generic"),
                          strength=m.get("strength"), frequency=m.get("frequency"), duration=m.get("duration"),
                          prescribed_on=when, active=True))
    for d in tables.get("diagnoses", []):
        db.add(Diagnosis(patient_id=pid, document_id=did, description=d["description"][:300],
                         icd10=d.get("icd10"), diagnosed_on=when))
    for r in tables.get("results", []):
        db.add(LabResult(patient_id=pid, document_id=did, test=r["test"], value=str(r["value"]),
                         value_num=r.get("value_num"), unit=r.get("unit"), ref_range=r.get("ref_range"),
                         flag=r.get("flag"), collected_on=when))
    for name, value in _vitals_from(doc):
        db.add(Vital(patient_id=pid, document_id=did, name=name, value=value, taken_on=when))

    # allergies and free-text conditions from forms
    allergy_text = f.get("allergies")
    if doc.doc_type == DocType.discharge_summary:
        allergy_text = f.get("allergies")
    if isinstance(allergy_text, str) and allergy_text.strip():
        for a in re.split(r"[;,]", allergy_text):
            a = re.sub(r"\(.*?\)", "", a).strip()
            if a and not re.search(r"no known|none|nil|nkda", a, re.I):
                db.add(Allergy(patient_id=pid, document_id=did, substance=a[:200]))
    if doc.doc_type == DocType.patient_encounter_form:
        if f.get("medications") and f["medications"] != "None":
            db.add(Medication(patient_id=pid, document_id=did, name=f["medications"], prescribed_on=when, active=True))
        if f.get("past_history") and f["past_history"] != "None reported":
            db.add(Diagnosis(patient_id=pid, document_id=did, description=f["past_history"], diagnosed_on=when))
        if f.get("complaint"):
            db.add(Diagnosis(patient_id=pid, document_id=did, description=f"Presented with: {f['complaint']}", diagnosed_on=when))
    if doc.doc_type == DocType.encounter_form_child:
        for d in str(f.get("diagnoses") or "").split(";"):
            if d.strip():
                db.add(Diagnosis(patient_id=pid, document_id=did, description=d.strip(), diagnosed_on=when))
        for rx in str(f.get("prescriptions") or "").split(";"):
            if rx.strip():
                db.add(Medication(patient_id=pid, document_id=did, name=rx.strip(), prescribed_on=when, active=True))
    if doc.doc_type == DocType.intake:
        # ticked conditions arrive as a list (tick boxes); a corrected value may be typed in as text
        conds = f.get("conditions") or []
        for c in conds if isinstance(conds, list) else str(conds).split(","):
            if str(c).strip():
                db.add(Diagnosis(patient_id=pid, document_id=did, description=str(c).strip(), diagnosed_on=when))
    # a newer prescription supersedes short courses from older ones
    if doc.doc_type in (DocType.prescription, DocType.discharge_summary) and when:
        for m in db.scalars(select(Medication).where(Medication.patient_id == pid, Medication.document_id != did)):
            if m.prescribed_on and m.prescribed_on < when and m.duration and re.search(r"\d+\s*days", m.duration):
                days = int(re.search(r"\d+", m.duration).group(0))
                if m.prescribed_on + dt.timedelta(days=days) < when:
                    m.active = False


def patient_from_document(doc: Document) -> dict:
    """Prefill for 'create patient from this document'."""
    f = (doc.extraction or {}).get("fields", {})
    name = next((f[k]["value"] for k in NAME_KEYS if f.get(k, {}).get("value")), None)
    if not name and f.get("first", {}).get("value"):
        name = f"{f['first']['value']} {f.get('last', {}).get('value', '')}".strip()
    dob = parse_date(f.get("dob", {}).get("value"))
    sex = f.get("sex", {}).get("value") or f.get("gender", {}).get("value")
    if not sex and f.get("age_sex", {}).get("value"):
        sex = "Female" if re.search(r"\bF", str(f["age_sex"]["value"])) else "Male"
    phone = f.get("phone", {}).get("value") or f.get("telephone", {}).get("value")
    return {"full_name": name, "dob": dob.isoformat() if dob else None, "sex": sex, "phone": phone}
