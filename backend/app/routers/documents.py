import asyncio
import hashlib
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, Response, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import select

from ..config import get_settings
from ..deps import CurrentUser, Db, Staff, audit, ensure_can_view_patient
from ..models import DocStatus, DocType, Document, Patient, Role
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


def _get_doc(db: Db, doc_id: int) -> Document:
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    return doc


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload(request: Request, db: Db, user: Staff, file: Annotated[UploadFile, File()],
                 patient_id: Annotated[int | None, Form()] = None,
                 doc_type: Annotated[DocType | None, Form()] = None) -> Document:
    """Store a scan/PDF (SHA-256 checked, encrypted) and queue it for OCR."""
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"File is over {limit // 2**20} MB")
    content_type = sniff_type(data)
    if content_type is None:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Upload a PDF, PNG, JPEG, TIFF or WEBP file")
    if patient_id is not None and db.get(Patient, patient_id) is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Patient not found")

    sha256 = hashlib.sha256(data).hexdigest()
    existing = db.scalar(select(Document.id).where(Document.sha256 == sha256))
    if existing is not None:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            {"message": "This file was already uploaded", "document_id": existing})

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
def get_document(doc_id: int, db: Db, user: Staff) -> Document:
    doc = _get_doc(db, doc_id)
    audit(db, user, "view_document", "document", doc.id)
    db.commit()
    return doc


@router.get("/{doc_id}/file")
def get_file(doc_id: int, db: Db, user: CurrentUser) -> Response:
    doc = _get_doc(db, doc_id)
    if user.role == Role.patient:
        if doc.patient_id is None or doc.status != DocStatus.approved:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
        ensure_can_view_patient(user, doc.patient_id)
    audit(db, user, "view_file", "document", doc.id)
    db.commit()
    return Response(storage.load(doc.sha256), media_type=doc.content_type,
                    headers={"Content-Disposition": f'inline; filename="document-{doc.id}"'})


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
