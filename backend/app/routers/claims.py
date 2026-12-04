"""Insurance claims: patients (or hospital staff) open a claim and attach documents; the system validates
and scores it; an insurance reviewer approves, rejects or asks for more documents (UC-03, UC-04)."""
import datetime as dt
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from ..deps import CurrentUser, Db, Reviewer, audit
from ..models import Claim, ClaimDocument, ClaimEvent, ClaimStatus, DocStatus, Document, Patient, Role, User
from ..services import claims as svc
from ..services.events import bus
from .documents import store_upload

router = APIRouter(prefix="/api/claims", tags=["claims"])
EDITABLE = (ClaimStatus.draft, ClaimStatus.incomplete, ClaimStatus.docs_requested)


def _get(db, claim_id: int, user: User) -> Claim:
    c = db.get(Claim, claim_id)
    if c is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Claim not found")
    if user.role == Role.patient and c.patient_id != user.patient_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Claim not found")
    if user.role == Role.insurance_reviewer and c.status == ClaimStatus.draft:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Claim not found")
    return c


def _editable(c: Claim, user: User, message: str = "Documents can't be changed on this claim now") -> None:
    """Papers can be added or removed only while the claim is with the patient / hospital, and never by a reviewer
    (a reviewer asks for papers through a decision instead)."""
    if c.status not in EDITABLE or user.role == Role.insurance_reviewer:
        raise HTTPException(status.HTTP_409_CONFLICT, message)


def _summary(db, c: Claim) -> dict:
    p = db.get(Patient, c.patient_id)
    return {"id": c.id, "claim_no": c.claim_no, "patient_id": c.patient_id, "patient_name": p.full_name if p else None,
            "status": c.status.value, "title": c.title, "score": c.score, "flagged": c.flagged,
            "claimed_amount": c.claimed_amount, "admissible_amount": c.admissible_amount,
            "approved_amount": c.approved_amount, "claim_type": c.claim_type,
            "documents": len(c.documents), "created_at": c.created_at.isoformat(),
            "submitted_at": c.submitted_at.isoformat() if c.submitted_at else None,
            "decided_at": c.decided_at.isoformat() if c.decided_at else None,
            "state_reason": (c.result or {}).get("state_reason"),
            "insurer": ((c.result or {}).get("summary") or {}).get("insurer")}


def _detail(db, c: Claim, user: User) -> dict:
    docs = svc.claim_documents(db, c)
    out = _summary(db, c)
    out.update({
        "result": c.result, "decision_note": c.decision_note,
        "reviewer": (db.get(User, c.reviewer_id).full_name if c.reviewer_id else None),
        "documents_list": [{"id": d.id, "filename": d.filename, "doc_type": d.doc_type.value, "status": d.status.value,
                            "confidence": d.confidence, "low_conf_fields": d.low_conf_fields, "ocr_engine": d.ocr_engine,
                            "title": (d.extraction or {}).get("title"), "width": (d.extraction or {}).get("width"),
                            "height": (d.extraction or {}).get("height"),
                            "date": d.document_date.isoformat() if d.document_date else None} for d in docs],
        "events": [{"at": e.at.isoformat(), "status": e.status, "note": e.note, "score": e.score,
                    "by": db.get(User, e.user_id).full_name if e.user_id else "System"} for e in c.events],
        "can_edit": c.status in EDITABLE and user.role in (Role.patient, Role.clinician, Role.admin),
        "can_decide": c.status == ClaimStatus.under_review and user.role in (Role.insurance_reviewer, Role.admin),
    })
    return out


class ClaimCreate(BaseModel):
    patient_id: int | None = None  # staff only; a patient always claims for themselves
    claim_type: Literal["reimbursement", "cashless"] = "reimbursement"


@router.post("", status_code=status.HTTP_201_CREATED)
def create(body: ClaimCreate, db: Db, user: CurrentUser) -> dict:
    if user.role == Role.patient:
        pid = user.patient_id
    elif user.role in (Role.clinician, Role.admin):
        pid = body.patient_id
    else:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Reviewers do not open claims")
    if pid is None or db.get(Patient, pid) is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Patient not found")
    c = Claim(claim_no="tmp", patient_id=pid, created_by=user.id, claim_type=body.claim_type)
    db.add(c)
    db.flush()
    c.claim_no = f"CLM-{dt.date.today():%Y}-{c.id:04d}"
    db.add(ClaimEvent(claim_id=c.id, user_id=user.id, status="draft", note="Claim opened"))
    audit(db, user, "create_claim", "claim", c.id)
    db.commit()
    return _detail(db, c, user)


@router.get("")
def list_claims(db: Db, user: CurrentUser, status_: str | None = None) -> list[dict]:
    q = select(Claim).order_by(Claim.updated_at.desc())
    if user.role == Role.patient:
        q = q.where(Claim.patient_id == user.patient_id)
    elif user.role == Role.insurance_reviewer:
        q = q.where(Claim.status != ClaimStatus.draft)
    if status_:
        q = q.where(Claim.status == ClaimStatus(status_))
    return [_summary(db, c) for c in db.scalars(q)]


@router.get("/{claim_id}")
def get_claim(claim_id: int, db: Db, user: CurrentUser) -> dict:
    c = _get(db, claim_id, user)
    audit(db, user, "view_claim", "claim", c.id)
    db.commit()
    return _detail(db, c, user)


@router.post("/{claim_id}/documents", status_code=status.HTTP_201_CREATED)
async def attach(claim_id: int, request: Request, db: Db, user: CurrentUser,
                 files: Annotated[list[UploadFile], File()],
                 sha256: Annotated[list[str] | None, Form()] = None) -> dict:
    """Upload one or more documents into the claim; each is OCR'd and extracted in the background.
    sha256 (optional, one per file in the same order): hashes the browser computed, checked on arrival."""
    c = _get(db, claim_id, user)
    _editable(c, user, "Documents can't be added to this claim now")
    hashes = sha256 if sha256 and len(sha256) == len(files) else [None] * len(files)
    added = []
    for f, expected in zip(files, hashes):
        doc = await store_upload(request, db, user, f, c.patient_id, allow_existing=True, expected_sha256=expected)
        if not any(cd.document_id == doc.id for cd in c.documents):
            c.documents.append(ClaimDocument(document_id=doc.id))
        added.append(doc.id)
    db.add(ClaimEvent(claim_id=c.id, user_id=user.id, status=c.status.value,
                      note=f"{len(added)} document(s) attached"))
    audit(db, user, "attach_documents", "claim", c.id, count=len(added))
    db.commit()
    return _detail(db, c, user)


@router.post("/{claim_id}/attach-existing")
def attach_existing(claim_id: int, document_ids: list[int], db: Db, user: CurrentUser) -> dict:
    """Attach documents already in the patient's record (e.g. a discharge summary the hospital uploaded)."""
    c = _get(db, claim_id, user)
    _editable(c, user, "Documents can't be added to this claim now")
    added = []
    for did in document_ids:
        d = db.get(Document, did)
        if d is None or d.patient_id != c.patient_id:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Document {did} is not this patient's")
        if not any(cd.document_id == did for cd in c.documents):
            c.documents.append(ClaimDocument(document_id=did))
            added.append(did)
    if added:
        db.add(ClaimEvent(claim_id=c.id, user_id=user.id, status=c.status.value,
                          note=f"{len(added)} document(s) from the record attached"))
    audit(db, user, "attach_existing_documents", "claim", c.id, document_ids=added)
    db.commit()
    return _detail(db, c, user)


@router.delete("/{claim_id}/documents/{document_id}")
def detach(claim_id: int, document_id: int, db: Db, user: CurrentUser) -> dict:
    c = _get(db, claim_id, user)
    _editable(c, user, "Claim is locked")
    before = len(c.documents)
    c.documents = [cd for cd in c.documents if cd.document_id != document_id]
    if len(c.documents) == before:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document is not on this claim")
    db.add(ClaimEvent(claim_id=c.id, user_id=user.id, status=c.status.value, note="1 document removed"))
    audit(db, user, "detach_document", "claim", c.id, document_id=document_id)
    db.commit()
    return _detail(db, c, user)


@router.post("/{claim_id}/submit")
def submit(claim_id: int, db: Db, user: CurrentUser) -> dict:
    """Consolidate, validate and score (UC-03). Incomplete claims go back to the patient."""
    c = _get(db, claim_id, user)
    if c.status not in EDITABLE:
        raise HTTPException(status.HTTP_409_CONFLICT, "Claim is already submitted")
    if user.role == Role.insurance_reviewer:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not allowed")
    docs = svc.claim_documents(db, c)
    if not docs:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Attach documents first")
    busy = [d for d in docs if d.status in (DocStatus.queued, DocStatus.ocr_running, DocStatus.extracting)]
    if busy:
        raise HTTPException(status.HTTP_409_CONFLICT, f"{len(busy)} document(s) are still being read - try again in a moment")
    svc.validate(db, c, user, "Submitted")
    audit(db, user, "submit_claim", "claim", c.id, score=c.score)
    db.commit()
    return _detail(db, c, user)


@router.post("/{claim_id}/revalidate")
def revalidate(claim_id: int, db: Db, user: CurrentUser) -> dict:
    c = _get(db, claim_id, user)
    if c.status in (ClaimStatus.draft, ClaimStatus.approved, ClaimStatus.rejected):
        raise HTTPException(status.HTTP_409_CONFLICT, "Only submitted, undecided claims are re-validated")
    svc.validate(db, c, user, "Re-validated on request")
    db.commit()
    return _detail(db, c, user)


class Decision(BaseModel):
    decision: Literal["approve", "reject", "request_docs"]
    note: str = Field(default="", max_length=2000)
    approved_amount: float | None = None


@router.post("/{claim_id}/decision")
def decide(claim_id: int, body: Decision, db: Db, user: Reviewer) -> dict:
    """Reviewer's decision (UC-04). Flagged claims need a written reason; everything is audit-logged."""
    c = _get(db, claim_id, user)
    if c.status != ClaimStatus.under_review:
        raise HTTPException(status.HTTP_409_CONFLICT, "Claim is not waiting for a decision")
    if (c.flagged or body.decision != "approve") and len(body.note.strip()) < 5:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Write a short reason for this decision")
    new = {"approve": ClaimStatus.approved, "reject": ClaimStatus.rejected,
           "request_docs": ClaimStatus.docs_requested}[body.decision]
    c.status = new
    c.reviewer_id = user.id
    c.decision_note = body.note.strip() or None
    if new == ClaimStatus.approved:
        c.approved_amount = body.approved_amount if body.approved_amount is not None else c.admissible_amount
    if new in (ClaimStatus.approved, ClaimStatus.rejected):
        c.decided_at = dt.datetime.now(dt.timezone.utc)
    db.add(ClaimEvent(claim_id=c.id, user_id=user.id, status=new.value, note=c.decision_note, score=c.score))
    msg = {"approve": f"Claim {c.claim_no} approved" + (f" - ₹{c.approved_amount:,.0f}" if c.approved_amount else ""),
           "reject": f"Claim {c.claim_no} rejected", "request_docs": f"More documents needed for claim {c.claim_no}"}
    svc.notify_patient(db, c, msg[body.decision], c.decision_note)
    audit(db, user, "claim_decision", "claim", c.id, decision=body.decision, score=c.score)
    db.commit()
    bus.publish({"type": "claim", "id": c.id, "status": c.status.value, "score": c.score})
    return _detail(db, c, user)
