"""Request / response bodies."""
import datetime as dt
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .models import DocStatus, DocType, FieldStatus, Role


class _Orm(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(_Orm):
    id: int
    email: str
    full_name: str
    role: Role
    patient_id: int | None
    is_active: bool


class UserCreate(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=255)
    full_name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=8, max_length=64)  # bcrypt reads at most 72 bytes
    role: Role
    patient_id: int | None = None


class UserUpdate(BaseModel):
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=8, max_length=64)


class PatientCreate(BaseModel):
    full_name: str = Field(min_length=1, max_length=200)
    dob: dt.date | None = None
    sex: str | None = Field(default=None, max_length=16)
    phone: str | None = Field(default=None, max_length=50)
    email: str | None = Field(default=None, max_length=255)
    address: str | None = Field(default=None, max_length=500)


class PatientSummary(_Orm):
    id: int
    mrn: str
    full_name: str
    dob: str | None
    sex: str | None


class PatientOut(PatientSummary):
    phone: str | None
    email: str | None
    address: str | None
    created_at: dt.datetime


class MedicationOut(_Orm):
    id: int
    document_id: int | None
    name: str
    generic: str | None
    strength: str | None
    dose: str | None
    frequency: str | None
    route: str | None
    duration: str | None
    prescribed_on: dt.date | None
    active: bool


class AllergyOut(_Orm):
    id: int
    document_id: int | None
    substance: str
    reaction: str | None
    severity: str | None


class DiagnosisOut(_Orm):
    id: int
    document_id: int | None
    description: str
    icd10: str | None
    diagnosed_on: dt.date | None


class LabResultOut(_Orm):
    id: int
    document_id: int | None
    test: str
    value: str
    value_num: float | None
    unit: str | None
    ref_range: str | None
    flag: str | None
    collected_on: dt.date | None


class DocumentOut(_Orm):
    id: int
    patient_id: int | None
    filename: str
    ocr_engine: str | None = None
    confidence: float | None = None
    low_conf_fields: int | None = None
    content_type: str
    size_bytes: int
    sha256: str
    doc_type: DocType
    status: DocStatus
    error: str | None
    ocr_ms: int | None
    document_date: dt.date | None
    created_at: dt.datetime
    updated_at: dt.datetime


class FieldOut(_Orm):
    id: int
    key: str
    label: str | None = None
    value: Any
    original: Any = None
    box: list | None = None
    confidence: float
    source: str
    status: FieldStatus


class DocumentDetail(DocumentOut):
    ocr_text: str | None
    fields: list[FieldOut]
    extraction: dict | None = None
    ocr_engine: str | None = None
    confidence: float | None = None
    low_conf_fields: int | None = None
    match_note: str | None = None


class VitalOut(_Orm):
    id: int
    document_id: int | None
    name: str
    value: str
    taken_on: dt.date | None


class PatientRecord(BaseModel):
    """Everything the dashboard shows for one patient."""

    patient: PatientOut
    medications: list[MedicationOut]
    allergies: list[AllergyOut]
    diagnoses: list[DiagnosisOut]
    lab_results: list[LabResultOut]
    vitals: list[VitalOut] = []
    documents: list[DocumentOut]
    alerts: list[dict] = []
