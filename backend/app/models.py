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


class DocType(str, enum.Enum):
    intake = "intake"
    prescription = "prescription"
    lab_report = "lab_report"
    discharge_summary = "discharge_summary"
    unknown = "unknown"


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
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)

    patient: Mapped[Patient | None] = relationship(back_populates="documents")
    fields: Mapped[list["ExtractedField"]] = relationship(cascade="all, delete-orphan")


class ExtractedField(Base):
    __tablename__ = "extracted_fields"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True)
    key: Mapped[str] = mapped_column(String(100))
    value: Mapped[Any] = mapped_column(EncryptedJSON)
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


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(64))  # login, view_patient, upload, view_file, ...
    entity: Mapped[str | None] = mapped_column(String(32))
    entity_id: Mapped[int | None] = mapped_column(Integer)
    detail: Mapped[dict | None] = mapped_column(JSON)  # never PHI
