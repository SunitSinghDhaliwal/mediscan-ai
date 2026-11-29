"""Clinical alerts for one patient, computed from the approved record each time it is viewed (so an
approval, correction or new document is reflected at once)."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Allergy, DocStatus, Document, LabResult, Medication, Patient, Vital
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
        str(f.value or "").lower().startswith(("no known", "none", "nil")) for d in docs for f in d.fields
        if f.key == "allergies")
    p = {"dob": patient.dob, "phone": patient.phone}
    return run_all(p, meds, allergies, labs, vitals, [], allergy_recorded)
