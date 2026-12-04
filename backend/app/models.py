"""Database tables.

Identifying data (patient name, DOB, contacts, address), raw OCR text and extracted values are
stored AES-256-GCM encrypted (`EncryptedText` / `EncryptedJSON`). Clinical tables (medications,
allergies, diagnoses, labs) carry no identifiers - only a patient_id - and stay queryable.
"""
import datetime as dt
import enum
import json
from typing import Any

from sqlalchemy import JSON, Boolean, Date, DateTime, Enum, Float, ForeignKey, Integer, LargeBinary, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator

from .db import Base
from .security import get_cipher


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


class EncryptedText(TypeDecorator):
    impl = LargeBinary
    cache_ok = True

    def process_bind_param(self, value: str | None, dialect) -> bytes | None:
        return None if value is None else get_cipher().encrypt(value.encode())

    def process_result_value(self, value: bytes | None, dialect) -> str | None:
        return None if value is None else get_cipher().decrypt(value).decode()


class EncryptedJSON(TypeDecorator):
    impl = LargeBinary
    cache_ok = True

    def process_bind_param(self, value: Any, dialect) -> bytes | None:
        return None if value is None else get_cipher().encrypt(json.dumps(value).encode())

    def process_result_value(self, value: bytes | None, dialect) -> Any:
        return None if value is None else json.loads(get_cipher().decrypt(value))


def _enum(cls: type[enum.Enum]) -> Enum:
    # stored as VARCHAR + values, so adding a member never needs an ALTER TYPE
    return Enum(cls, native_enum=False, length=32, values_callable=lambda c: [m.value for m in c])


class Role(str, enum.Enum):
    admin = "admin"
    clinician = "clinician"
    patient = "patient"
    insurance_reviewer = "insurance_reviewer"


class DocType(str, enum.Enum):
    intake = "intake"
    prescription = "prescription"
    lab_report = "lab_report"
    discharge_summary = "discharge_summary"
    patient_encounter_form = "patient_encounter_form"
    encounter_form_child = "encounter_form_child"
    hospital_bill = "hospital_bill"
    payment_receipt = "payment_receipt"
    claim_form = "claim_form"
    policy_schedule = "policy_schedule"
    medical_certificate = "medical_certificate"
    vaccination_card = "vaccination_card"
    unknown = "unknown"


CLINICAL_TYPES = {DocType.intake, DocType.prescription, DocType.lab_report, DocType.discharge_summary,
                  DocType.patient_encounter_form, DocType.encounter_form_child}
INSURANCE_TYPES = {DocType.hospital_bill, DocType.payment_receipt, DocType.claim_form, DocType.policy_schedule}


class DocStatus(str, enum.Enum):
    queued = "queued"
    ocr_running = "ocr_running"
    extracting = "extracting"
    needs_review = "needs_review"  # extracted, waiting for a clinician
    approved = "approved"  # reviewed; its data is part of the patient record
    failed = "failed"


class FieldStatus(str, enum.Enum):
    pending = "pending"
    accepted = "accepted"
    corrected = "corrected"
    rejected = "rejected"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(100))
    full_name: Mapped[str] = mapped_column(String(200))
    role: Mapped[Role] = mapped_column(_enum(Role))
    patient_id: Mapped[int | None] = mapped_column(ForeignKey("patients.id"), unique=True)  # role=patient only
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Patient(Base):
    __tablename__ = "patients"

    id: Mapped[int] = mapped_column(primary_key=True)
    mrn: Mapped[str] = mapped_column(String(32), unique=True, index=True)  # medical record number
    full_name: Mapped[str] = mapped_column(EncryptedText)
    dob: Mapped[str | None] = mapped_column(EncryptedText)  # ISO yyyy-mm-dd
    sex: Mapped[str | None] = mapped_column(String(16))
    phone: Mapped[str | None] = mapped_column(EncryptedText)
    email: Mapped[str | None] = mapped_column(EncryptedText)
    address: Mapped[str | None] = mapped_column(EncryptedText)
    created_by: Mapped[int | None] = mapped_column(Integer)  # users.id; no FK - users already references patients
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now)

    documents: Mapped[list["Document"]] = relationship(back_populates="patient")
    medications: Mapped[list["Medication"]] = relationship()
    allergies: Mapped[list["Allergy"]] = relationship()
    diagnoses: Mapped[list["Diagnosis"]] = relationship()
    lab_results: Mapped[list["LabResult"]] = relationship()


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int | None] = mapped_column(ForeignKey("patients.id"), index=True)
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    doc_type: Mapped[DocType] = mapped_column(_enum(DocType), default=DocType.unknown)
    status: Mapped[DocStatus] = mapped_column(_enum(DocStatus), default=DocStatus.queued, index=True)
    error: Mapped[str | None] = mapped_column(Text)
    ocr_text: Mapped[str | None] = mapped_column(EncryptedText)
    ocr_ms: Mapped[int | None] = mapped_column(Integer)
    document_date: Mapped[dt.date | None] = mapped_column(Date)
    # extraction output: fields, tables, OCR lines with boxes (encrypted - holds PHI)
    extraction: Mapped[dict | None] = mapped_column(EncryptedJSON)
    ocr_engine: Mapped[str | None] = mapped_column(String(40))
    confidence: Mapped[float | None] = mapped_column(Float)
    low_conf_fields: Mapped[int | None] = mapped_column(Integer)
    match_note: Mapped[str | None] = mapped_column(String(200))  # how the patient was matched
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)

    patient: Mapped[Patient | None] = relationship(back_populates="documents")
    fields: Mapped[list["ExtractedField"]] = relationship(cascade="all, delete-orphan")


class ExtractedField(Base):
    __tablename__ = "extracted_fields"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True)
    key: Mapped[str] = mapped_column(String(100))
    label: Mapped[str | None] = mapped_column(String(120))
    value: Mapped[Any] = mapped_column(EncryptedJSON)
    original: Mapped[Any] = mapped_column(EncryptedJSON, nullable=True)  # as extracted, kept when corrected
    box: Mapped[list | None] = mapped_column(JSON)  # [x0, y0, x1, y1] on the page image
    confidence: Mapped[float] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(32))  # parser | ner | manual
    status: Mapped[FieldStatus] = mapped_column(_enum(FieldStatus), default=FieldStatus.pending)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))


class Medication(Base):
    __tablename__ = "medications"

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    document_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id"))
    name: Mapped[str] = mapped_column(String(200))  # as written, e.g. "Augmentin 625 Duo"
    generic: Mapped[str | None] = mapped_column(String(300))  # e.g. "amoxicillin + clavulanic acid"
    strength: Mapped[str | None] = mapped_column(String(100))
    dose: Mapped[str | None] = mapped_column(String(100))
    frequency: Mapped[str | None] = mapped_column(String(100))
    route: Mapped[str | None] = mapped_column(String(50))
    duration: Mapped[str | None] = mapped_column(String(100))
    prescribed_on: Mapped[dt.date | None] = mapped_column(Date)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Allergy(Base):
    __tablename__ = "allergies"

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    document_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id"))
    substance: Mapped[str] = mapped_column(String(200))
    reaction: Mapped[str | None] = mapped_column(String(200))
    severity: Mapped[str | None] = mapped_column(String(50))


class Diagnosis(Base):
    __tablename__ = "diagnoses"

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    document_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id"))
    description: Mapped[str] = mapped_column(String(300))
    icd10: Mapped[str | None] = mapped_column(String(16))
    diagnosed_on: Mapped[dt.date | None] = mapped_column(Date)


class LabResult(Base):
    __tablename__ = "lab_results"

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    document_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id"))
    test: Mapped[str] = mapped_column(String(150))
    value: Mapped[str] = mapped_column(String(50))
    value_num: Mapped[float | None] = mapped_column(Float)
    unit: Mapped[str | None] = mapped_column(String(50))
    ref_range: Mapped[str | None] = mapped_column(String(100))
    flag: Mapped[str | None] = mapped_column(String(8))  # H | L | N
    collected_on: Mapped[dt.date | None] = mapped_column(Date)


class Vital(Base):
    __tablename__ = "vitals"

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    document_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id"))
    name: Mapped[str] = mapped_column(String(30))  # bp, pulse, temp, spo2, rr, glucose, gcs
    value: Mapped[str] = mapped_column(String(30))
    taken_on: Mapped[dt.date | None] = mapped_column(Date)


class ClaimStatus(str, enum.Enum):
    draft = "draft"  # patient still attaching documents
    incomplete = "incomplete"  # submitted, required document missing - back to the patient
    under_review = "under_review"  # validated and scored, waiting for the reviewer
    docs_requested = "docs_requested"  # reviewer asked for more documents
    approved = "approved"
    rejected = "rejected"


class Claim(Base):
    __tablename__ = "claims"

    id: Mapped[int] = mapped_column(primary_key=True)
    claim_no: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    claim_type: Mapped[str] = mapped_column(String(20), default="reimbursement")
    status: Mapped[ClaimStatus] = mapped_column(_enum(ClaimStatus), default=ClaimStatus.draft, index=True)
    title: Mapped[str | None] = mapped_column(String(200))  # e.g. "Acute appendicitis, Aug 2026"
    score: Mapped[int | None] = mapped_column(Integer)
    flagged: Mapped[bool] = mapped_column(Boolean, default=False)
    result: Mapped[dict | None] = mapped_column(EncryptedJSON)  # checker output (checks, parts, admissible)
    claimed_amount: Mapped[float | None] = mapped_column(Float)
    admissible_amount: Mapped[float | None] = mapped_column(Float)
    approved_amount: Mapped[float | None] = mapped_column(Float)
    reviewer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    decision_note: Mapped[str | None] = mapped_column(Text)
    submitted_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    decided_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)

    documents: Mapped[list["ClaimDocument"]] = relationship(cascade="all, delete-orphan")
    events: Mapped[list["ClaimEvent"]] = relationship(cascade="all, delete-orphan", order_by="ClaimEvent.at")


class ClaimDocument(Base):
    __tablename__ = "claim_documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    claim_id: Mapped[int] = mapped_column(ForeignKey("claims.id"), index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True)


class ClaimEvent(Base):
    """The claim's state history (Figure 4.7) - shown as a timeline to patient and reviewer."""
    __tablename__ = "claim_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    claim_id: Mapped[int] = mapped_column(ForeignKey("claims.id"), index=True)
    at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(32))
    note: Mapped[str | None] = mapped_column(Text)
    score: Mapped[int | None] = mapped_column(Integer)


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now)
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str | None] = mapped_column(Text)
    link: Mapped[str | None] = mapped_column(String(200))
    read: Mapped[bool] = mapped_column(Boolean, default=False)


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(64))  # login, view_patient, upload, view_file, ...
    entity: Mapped[str | None] = mapped_column(String(32))
    entity_id: Mapped[int | None] = mapped_column(Integer)
    detail: Mapped[dict | None] = mapped_column(JSON)  # never PHI
