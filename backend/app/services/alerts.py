"""Clinical alerts for one patient, computed from the approved record each time it is viewed (so an
approval, correction or new document is reflected at once)."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Allergy, Diagnosis, DocStatus, Document, FieldStatus, LabResult, Medication, Patient, Vital
from .ocr import ROOT  # noqa: F401

from mediscan.clinical.alerts import run_all  # noqa: E402


def patient_alerts(db: Session, patient: Patient) -> list[dict]:
    pid = patient.id
    approved = {d.id for d in db.scalars(select(Document).where(Document.patient_id == pid,
                                                                  Document.status == DocStatus.approved))}
    meds = [{"id": m.id, "document_id": m.document_id, "name": m.name, "generic": m.generic, "active": m.active}
            for m in db.scalars(select(Medication).where(Medication.patient_id == pid))]
    allergies = [{"id": a.id, "document_id": a.document_id, "substance": a.substance}
                 for a in db.scalars(select(Allergy).where(Allergy.patient_id == pid))]
    labs = [{"id": l.id, "document_id": l.document_id, "test": l.test, "value_num": l.value_num, "unit": l.unit,
             "flag": l.flag, "ref_range": l.ref_range, "collected_on": l.collected_on.isoformat() if l.collected_on else None}
            for l in db.scalars(select(LabResult).where(LabResult.patient_id == pid))]
    vit_rows = list(db.scalars(select(Vital).where(Vital.patient_id == pid).order_by(Vital.taken_on)))
    latest: dict[str, Vital] = {}
    for v in vit_rows:
        latest[v.name] = v
    vitals = [{"name": v.name, "value": v.value, "document_id": v.document_id} for v in latest.values()]
    docs = db.scalars(select(Document).where(Document.id.in_(approved))) if approved else []
    allergy_recorded = bool(allergies) or any(
        (f.key == "allergies" and str(f.value or "").lower().startswith(("no known", "none", "nil")))
        or (f.key == "has_allergies" and str(f.value or "").lower() == "no")  # intake form tick box
        for d in docs for f in d.fields if f.status != FieldStatus.rejected)
    p = {"dob": patient.dob, "phone": patient.phone}
    history = [{"name": v.name, "value": v.value, "document_id": v.document_id} for v in vit_rows]
    conditions = [d.description or "" for d in db.scalars(select(Diagnosis).where(Diagnosis.patient_id == pid))]
    alerts = run_all(p, meds, allergies, labs, vitals, [], allergy_recorded, history, conditions)
    names = {("medication", m["id"]): m["name"] for m in meds} | {("allergy", a["id"]): a["substance"] for a in allergies} \
        | {("lab", l["id"]): l["test"] for l in labs}
    vital_names = {v["document_id"]: v["name"] for v in vitals}
    cache: dict[int, Document | None] = {}
    for a in alerts:
        for e in a.get("evidence", []):
            did = e.get("document_id")
            if not did:
                continue
            if did not in cache:
                cache[did] = db.get(Document, did)
            doc = cache[did]
            if doc is None or not doc.extraction:
                continue
            name = names.get((e.get("type"), e.get("id"))) or (vital_names.get(did) if e.get("type") == "vital" else None)
            e.update(_locate(doc, e.get("type"), name))
    return alerts


VITAL_KEYS = {"bp": "bp", "pulse": "pulse", "temp": "temp", "spo2": "spo2", "sao2": "spo2"}


def _locate(doc: Document, kind: str | None, name: str | None) -> dict:
    """Where on the scan an alert's evidence was read: the field or table row, its box and the page size,
    so the UI can show the snippet of paper next to the alert."""
    ext = doc.extraction or {}
    fields, tables = ext.get("fields", {}), ext.get("tables", {})
    out = {"doc_type": doc.doc_type.value, "date": doc.document_date.isoformat() if doc.document_date else None,
           "width": ext.get("width"), "height": ext.get("height"), "name": name}
    hit = None
    low = (name or "").lower()
    if kind == "allergy":
        hit = fields.get("allergies")
    elif kind == "medication":
        row = next((r for r in tables.get("medications", []) if r.get("box") and low and
                    (low in str(r.get("name", "")).lower() or str(r.get("name", "")).lower() in low)), None)
        hit = row or fields.get("medications")
        if row:
            hit = {"box": row["box"], "value": " ".join(str(row.get(k) or "") for k in ("name", "strength", "frequency", "duration")).strip()}
    elif kind == "lab":
        row = next((r for r in tables.get("results", []) if r.get("box") and low and low == str(r.get("test", "")).lower()), None)
        if row:
            hit = {"box": row["box"], "value": f"{row.get('test')} {row.get('value')} {row.get('unit') or ''}".strip()}
    elif kind == "vital":
        hit = fields.get(VITAL_KEYS.get(low, low)) or fields.get(f"vitals.{low}.1")
    if hit and hit.get("box"):
        out["box"] = hit["box"]
        out["value"] = hit.get("value") if not isinstance(hit.get("value"), list) else ", ".join(map(str, hit["value"]))
    return out
