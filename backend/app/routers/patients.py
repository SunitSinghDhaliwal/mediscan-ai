import uuid

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..deps import CurrentUser, Db, Staff, audit, ensure_can_view_patient
from ..models import Allergy, Diagnosis, DocStatus, Document, LabResult, Medication, Patient, Role, User, Vital
from ..services.alerts import patient_alerts
from ..schemas import PatientCreate, PatientOut, PatientRecord, PatientSummary

router = APIRouter(prefix="/api/patients", tags=["patients"])


def _norm(s: str) -> str:
    return " ".join(s.lower().split())


@router.get("/overview")
def overview(db: Db, user: Staff) -> list[dict]:
    """Patient list with alert counts for the clinician home screen."""
    out = []
    for p in db.scalars(select(Patient).order_by(Patient.id.desc())):
        alerts = patient_alerts(db, p)
        last = db.scalar(select(Document.created_at).where(Document.patient_id == p.id).order_by(Document.created_at.desc()))
        out.append({"id": p.id, "mrn": p.mrn, "full_name": p.full_name, "dob": p.dob, "sex": p.sex,
                    "critical": sum(a["severity"] == "critical" for a in alerts),
                    "major": sum(a["severity"] == "major" for a in alerts), "alerts": len(alerts),
                    "top_alert": alerts[0]["title"] if alerts else None,
                    "documents": db.query(Document).filter(Document.patient_id == p.id).count(),
                    "last_activity": last.isoformat() if last else None})
    return out


@router.get("", response_model=list[PatientSummary])
def search_patients(db: Db, user: Staff, q: str = "", limit: int = 50) -> list[Patient]:
    """Search by MRN or any part of the name. Names are encrypted, so matching happens here, not in
    SQL - fine for a clinic's worth of patients; a larger deployment would add a blind index."""
    patients = db.scalars(select(Patient).order_by(Patient.id.desc())).all()
    if q.strip():
        needle = _norm(q)
        patients = [p for p in patients if needle in p.mrn.lower() or needle in _norm(p.full_name)]
    return list(patients[: max(1, min(limit, 200))])


@router.post("", response_model=PatientOut, status_code=status.HTTP_201_CREATED)
def create_patient(body: PatientCreate, db: Db, user: Staff) -> Patient:
    data = body.model_dump()
    data["dob"] = body.dob.isoformat() if body.dob else None
    patient = Patient(**data, mrn=uuid.uuid4().hex, created_by=user.id)
    db.add(patient)
    db.flush()
    patient.mrn = f"MS{patient.id:06d}"
    audit(db, user, "create_patient", "patient", patient.id)
    db.commit()
    return patient


def _record(db: Session, user: User, patient: Patient) -> PatientRecord:
    docs = select(Document).where(Document.patient_id == patient.id).order_by(Document.created_at.desc())
    if user.role == Role.patient:  # patients see only reviewed documents
        docs = docs.where(Document.status == DocStatus.approved)
    pid = patient.id
    return PatientRecord.model_validate({
        "patient": patient,
        "medications": db.scalars(select(Medication).where(Medication.patient_id == pid)
                                  .order_by(Medication.prescribed_on.desc())).all(),
        "allergies": db.scalars(select(Allergy).where(Allergy.patient_id == pid)).all(),
        "diagnoses": db.scalars(select(Diagnosis).where(Diagnosis.patient_id == pid)
                                .order_by(Diagnosis.diagnosed_on.desc())).all(),
        "lab_results": db.scalars(select(LabResult).where(LabResult.patient_id == pid)
                                  .order_by(LabResult.test, LabResult.collected_on)).all(),
        "vitals": db.scalars(select(Vital).where(Vital.patient_id == pid).order_by(Vital.taken_on)).all(),
        "documents": db.scalars(docs).all(),
        "alerts": patient_alerts(db, patient),
    }, from_attributes=True)


@router.get("/me", response_model=PatientRecord)
def my_record(db: Db, user: CurrentUser) -> PatientRecord:
    """The logged-in patient's own record."""
    if user.role != Role.patient or user.patient_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No patient record is linked to this account")
    return get_patient(user.patient_id, db, user)


@router.get("/{patient_id}", response_model=PatientRecord)
def get_patient(patient_id: int, db: Db, user: CurrentUser) -> PatientRecord:
    ensure_can_view_patient(user, patient_id)
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Patient not found")
    audit(db, user, "view_patient", "patient", patient_id)
    db.commit()
    return _record(db, user, patient)
