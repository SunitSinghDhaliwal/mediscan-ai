import asyncio
import hashlib
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, Response, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import select

from ..config import get_settings
import datetime as dt

from ..deps import CurrentUser, Db, Staff, audit, ensure_can_view_patient
from ..models import (Claim, ClaimDocument, ClaimStatus, DocStatus, DocType, Document, ExtractedField, FieldStatus,
                      Patient, Role, User)
from ..services import records
from ..schemas import DocumentDetail, DocumentOut
from ..services import storage
from ..services.events import bus

router = APIRouter(prefix="/api/documents", tags=["documents"])

# the type comes from the file's first bytes, never from the client's Content-Type header
_MAGIC = [
    (b"%PDF-", "application/pdf"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"II*\x00", "image/tiff"),
    (b"MM\x00*", "image/tiff"),
]


def sniff_type(data: bytes) -> str | None:
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return next((ctype for magic, ctype in _MAGIC if data.startswith(magic)), None)


def _file_bytes(db, user: User, doc: Document) -> bytes:
    """The stored file, re-hashed on every read; a mismatch is logged and refused instead of shown."""
    try:
        return storage.load(doc.sha256)
    except storage.IntegrityError:
        audit(db, user, "integrity_failure", "document", doc.id)
        db.commit()
        raise HTTPException(status.HTTP_409_CONFLICT, "This file failed its SHA-256 integrity check and can't be shown")
    except FileNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "The stored file is missing")


def _get_doc(db: Db, doc_id: int) -> Document:
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    return doc


def can_view(db, user: User, doc: Document) -> bool:
    """Staff: everything. Reviewer: documents attached to submitted claims. Patient: their own approved
    documents and anything attached to their own claims."""
    if user.role in (Role.admin, Role.clinician):
        return True
    claim_ids = list(db.scalars(select(ClaimDocument.claim_id).where(ClaimDocument.document_id == doc.id)))
    claims = [db.get(Claim, c) for c in claim_ids]
    if user.role == Role.insurance_reviewer:
        return any(c and c.status != ClaimStatus.draft for c in claims)
    if user.role == Role.patient:
        return (doc.patient_id == user.patient_id and doc.status == DocStatus.approved) or \
            any(c and c.patient_id == user.patient_id for c in claims)
    return False


async def store_upload(request: Request, db, user: User, file: UploadFile, patient_id: int | None,
                       doc_type: DocType | None = None, allow_existing: bool = False,
                       expected_sha256: str | None = None) -> Document:
    """Integrity at ingestion: the file's SHA-256 is computed here and, when the browser sent the hash it
    computed before uploading (expected_sha256), the two must match or the file is rejected."""
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"File is over {limit // 2**20} MB")
    sha256 = hashlib.sha256(data).hexdigest()
    if expected_sha256 and expected_sha256.strip().lower() != sha256:
        audit(db, user, "upload_rejected", "document", None, reason="sha256_mismatch", size=len(data))
        db.commit()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            {"message": "The file changed on the way: its SHA-256 doesn't match the one computed "
                                        "before upload. Upload it again.", "sha256": sha256})
    content_type = sniff_type(data)
    if content_type is None:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Upload a PDF, PNG, JPEG, TIFF or WEBP file")
    if patient_id is not None and db.get(Patient, patient_id) is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Patient not found")

    existing = db.scalar(select(Document).where(Document.sha256 == sha256))
    if existing is not None:
        if allow_existing:
            if existing.patient_id is not None and existing.patient_id != patient_id:
                # don't link (and so reveal) a document that belongs to someone else
                raise HTTPException(status.HTTP_409_CONFLICT,
                                    "This file is already in MediScan under a different patient. "
                                    "Ask the hospital desk to check it.")
            return existing
        raise HTTPException(status.HTTP_409_CONFLICT,
                            {"message": "This file was already uploaded", "document_id": existing.id})

    await asyncio.to_thread(storage.save, sha256, data)
    doc = Document(patient_id=patient_id, uploaded_by=user.id, filename=file.filename or "upload",
                   content_type=content_type, size_bytes=len(data), sha256=sha256,
                   doc_type=doc_type or DocType.unknown, status=DocStatus.queued)
    db.add(doc)
    db.flush()
    audit(db, user, "upload", "document", doc.id, size=len(data), content_type=content_type)
    db.commit()
    request.app.state.jobs.submit(doc.id)
    bus.publish({"type": "document", "id": doc.id, "status": doc.status.value,
                 "doc_type": doc.doc_type.value, "patient_id": doc.patient_id})
    return doc


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload(request: Request, db: Db, user: Staff, file: Annotated[UploadFile, File()],
                 patient_id: Annotated[int | None, Form()] = None,
                 doc_type: Annotated[DocType | None, Form()] = None,
                 sha256: Annotated[str | None, Form()] = None) -> Document:
    """Store a scan/PDF (SHA-256 checked against the browser's hash when sent, encrypted) and queue it for
    OCR + extraction."""
    return await store_upload(request, db, user, file, patient_id, doc_type, expected_sha256=sha256)


@router.get("", response_model=list[DocumentOut])
def list_documents(db: Db, user: Staff, status_: Annotated[DocStatus | None, Query(alias="status")] = None,
                   patient_id: int | None = None, unassigned: bool = False, limit: int = 100) -> list[Document]:
    q = select(Document).order_by(Document.created_at.desc()).limit(max(1, min(limit, 500)))
    if status_ is not None:
        q = q.where(Document.status == status_)
    if patient_id is not None:
        q = q.where(Document.patient_id == patient_id)
    if unassigned:
        q = q.where(Document.patient_id.is_(None))
    return list(db.scalars(q))


@router.get("/{doc_id}", response_model=DocumentDetail)
def get_document(doc_id: int, db: Db, user: CurrentUser) -> Document:
    doc = _get_doc(db, doc_id)
    if not can_view(db, user, doc):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    audit(db, user, "view_document", "document", doc.id)
    db.commit()
    return doc


@router.get("/{doc_id}/file")
def get_file(doc_id: int, db: Db, user: CurrentUser) -> Response:
    doc = _get_doc(db, doc_id)
    if not can_view(db, user, doc):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    audit(db, user, "view_file", "document", doc.id)
    db.commit()
    return Response(_file_bytes(db, user, doc), media_type=doc.content_type,
                    headers={"Content-Disposition": f'inline; filename="document-{doc.id}"'})


@router.get("/{doc_id}/page")
def get_page(doc_id: int, db: Db, user: CurrentUser) -> Response:
    """The image the extraction coordinates refer to (every page straightened and stacked), as JPEG."""
    import cv2

    from ..services.ocr import ROOT  # noqa: F401
    from mediscan.extract.image import document_image

    doc = _get_doc(db, doc_id)
    if not can_view(db, user, doc):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    img = document_image(_file_bytes(db, user, doc), (doc.extraction or {}).get("rotations"))
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])
    audit(db, user, "view_file", "document", doc.id)
    db.commit()
    return Response(buf.tobytes(), media_type="image/jpeg", headers={"Cache-Control": "private, max-age=600"})


class DocumentPatch(BaseModel):
    patient_id: int | None = None
    doc_type: DocType | None = None


@router.patch("/{doc_id}", response_model=DocumentOut)
def update_document(doc_id: int, body: DocumentPatch, db: Db, user: Staff) -> Document:
    """Link a document to a patient and/or correct its type."""
    doc = _get_doc(db, doc_id)
    changes = body.model_dump(exclude_unset=True)
    if changes.get("patient_id") is not None and db.get(Patient, changes["patient_id"]) is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Patient not found")
    for k, v in changes.items():
        setattr(doc, k, v)
    audit(db, user, "update_document", "document", doc.id, fields=sorted(changes))
    db.commit()
    return doc


@router.post("/{doc_id}/retry", response_model=DocumentOut)
def retry(doc_id: int, request: Request, db: Db, user: Staff) -> Document:
    doc = _get_doc(db, doc_id)
    if doc.status != DocStatus.failed:
        raise HTTPException(status.HTTP_409_CONFLICT, "Only failed documents can be retried")
    doc.status, doc.error = DocStatus.queued, None
    audit(db, user, "retry_document", "document", doc.id)
    db.commit()
    request.app.state.loop.call_soon_threadsafe(request.app.state.jobs.submit, doc.id)
    return doc


class FieldReview(BaseModel):
    status: FieldStatus
    value: object | None = None


@router.patch("/{doc_id}/fields/{field_id}")
def review_field(doc_id: int, field_id: int, body: FieldReview, db: Db, user: Staff) -> dict:
    """Accept, correct (with a new value) or reject one extracted field."""
    f = db.get(ExtractedField, field_id)
    if f is None or f.document_id != doc_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Field not found")
    if body.status == FieldStatus.corrected:
        if f.original is None:
            f.original = f.value
        f.value = body.value
    f.status = body.status
    f.reviewed_by, f.reviewed_at = user.id, dt.datetime.now(dt.timezone.utc)
    audit(db, user, "review_field", "document", doc_id, field=f.key, status=body.status.value)
    db.commit()
    return {"id": f.id, "key": f.key, "value": f.value, "status": f.status.value, "original": f.original}


@router.post("/{doc_id}/accept-all")
def accept_confident(doc_id: int, db: Db, user: Staff) -> dict:
    """Accept every pending field at or above the review threshold."""
    doc = _get_doc(db, doc_id)
    n = 0
    for f in doc.fields:
        if f.status == FieldStatus.pending and f.confidence >= get_settings().review_threshold:
            f.status, f.reviewed_by = FieldStatus.accepted, user.id
            n += 1
    audit(db, user, "accept_fields", "document", doc_id, count=n)
    db.commit()
    return {"accepted": n}


@router.post("/{doc_id}/approve", response_model=DocumentOut)
def approve(doc_id: int, db: Db, user: Staff) -> Document:
    """Reviewed: the document's data becomes part of the patient record. Values read with confidence below the
    review threshold must have been checked (accepted, corrected or rejected) first; the remaining pending
    values were read confidently and count as accepted."""
    doc = _get_doc(db, doc_id)
    if doc.status not in (DocStatus.needs_review, DocStatus.approved):
        raise HTTPException(status.HTTP_409_CONFLICT, "Document is not ready for approval")
    if doc.patient_id is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Link the document to a patient first")
    unchecked = records.unchecked_fields(doc, get_settings().review_threshold)
    if unchecked:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            {"message": f"{len(unchecked)} value(s) read with low confidence still need checking",
                             "fields": [f.key for f in unchecked]})
    for f in doc.fields:
        if f.status == FieldStatus.pending:
            f.status = FieldStatus.accepted
    doc.status = DocStatus.approved
    doc.reviewed_by, doc.reviewed_at = user.id, dt.datetime.now(dt.timezone.utc)
    records.apply_to_record(db, doc)
    audit(db, user, "approve_document", "document", doc.id)
    db.commit()
    bus.publish({"type": "document", "id": doc.id, "status": doc.status.value, "doc_type": doc.doc_type.value,
                 "patient_id": doc.patient_id})
    return doc


@router.get("/{doc_id}/patient-prefill")
def patient_prefill(doc_id: int, db: Db, user: Staff) -> dict:
    return records.patient_from_document(_get_doc(db, doc_id))


@router.post("/{doc_id}/reprocess", response_model=DocumentOut)
def reprocess(doc_id: int, request: Request, db: Db, user: Staff) -> Document:
    """Run OCR + extraction again (e.g. after the GPU OCR server came online)."""
    doc = _get_doc(db, doc_id)
    doc.status, doc.error = DocStatus.queued, None
    audit(db, user, "reprocess_document", "document", doc.id)
    db.commit()
    request.app.state.loop.call_soon_threadsafe(request.app.state.jobs.submit, doc.id)
    return doc
