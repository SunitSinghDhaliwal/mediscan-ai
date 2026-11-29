"""Claim lifecycle (Figure 4.7): draft -> submitted -> consolidated + validated -> incomplete (back to the
patient) or scored -> under review -> approved / rejected, with 'request documents' looping back."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import new_session
from ..models import Claim, ClaimDocument, ClaimEvent, ClaimStatus, DocStatus, Document, FieldStatus, Notification, Role, User
from .events import bus
from .ocr import ROOT  # noqa: F401  (puts mediscan on sys.path)

from mediscan.insurance.checker import check_claim  # noqa: E402

WAITING = (ClaimStatus.incomplete, ClaimStatus.docs_requested, ClaimStatus.under_review)


def claim_documents(db: Session, claim: Claim) -> list[Document]:
    ids = [cd.document_id for cd in claim.documents]
    return list(db.scalars(select(Document).where(Document.id.in_(ids)).order_by(Document.id))) if ids else []


def doc_input(doc: Document) -> dict:
    """Extraction output with reviewers' corrections applied."""
    ext = doc.extraction or {"fields": {}, "tables": {}}
    fields = {k: dict(v) for k, v in ext.get("fields", {}).items()}
    for f in doc.fields:
        if f.key in fields:
            if f.status == FieldStatus.corrected:
                fields[f.key].update(value=f.value, conf=1.0, status="corrected")
            elif f.status == FieldStatus.accepted:
                fields[f.key].update(conf=1.0, status="accepted")
    return {"id": doc.id, "doc_type": doc.doc_type.value, "title": ext.get("title"), "fields": fields,
            "tables": ext.get("tables", {}), "sha256": doc.sha256}


def validate(db: Session, claim: Claim, user: User | None, note: str | None = None) -> dict:
    docs = claim_documents(db, claim)
    pending = [d for d in docs if d.status in (DocStatus.queued, DocStatus.ocr_running, DocStatus.extracting)]
    other = select(Claim).where(Claim.id != claim.id, Claim.status != ClaimStatus.draft)
    other_bills, other_hashes = set(), set()
    for c in db.scalars(other):
        for d in claim_documents(db, c):
            other_hashes.add(d.sha256)
            ext = d.extraction or {}
            bn = ext.get("fields", {}).get("bill_no", {}).get("value") if ext.get("doc_type") == "hospital_bill" else None
            if bn:
                other_bills.add(str(bn).strip())
    result = check_claim([doc_input(d) for d in docs if d.extraction], claim.claim_type, other_bills, other_hashes)
    result["documents_processing"] = len(pending)
    claim.result = result
    claim.score = result["score"]
    claim.flagged = result["state"] == "manual_review"
    claim.admissible_amount = result["admissible"]["amount"]
    claim.claimed_amount = result["admissible"].get("claimed") or result["admissible"].get("billed")
    s = result["summary"]
    if s.get("diagnosis"):
        when = s.get("admitted")
        claim.title = f"{s['diagnosis']}" + (f", {dt.date.fromisoformat(when):%b %Y}" if when else "")
    new = ClaimStatus.incomplete if result["state"] == "incomplete" else ClaimStatus.under_review
    claim.status = new
    if claim.submitted_at is None:
        claim.submitted_at = dt.datetime.now(dt.timezone.utc)
    db.add(ClaimEvent(claim_id=claim.id, user_id=user.id if user else None, status=new.value, score=claim.score,
                      note=note or result["state_reason"]))
    if new == ClaimStatus.incomplete:
        notify_patient(db, claim, "Your claim needs more documents", result["state_reason"])
    else:
        for r in db.scalars(select(User).where(User.role == Role.insurance_reviewer, User.is_active.is_(True))):
            db.add(Notification(user_id=r.id, title=f"Claim {claim.claim_no} ready for review",
                                body=f"Score {claim.score}" + (" - flagged for manual review" if claim.flagged else ""),
                                link=f"/review/claims/{claim.id}"))
    bus.publish({"type": "claim", "id": claim.id, "status": claim.status.value, "score": claim.score})
    return result


def revalidate_if_waiting(claim_id: int) -> None:
    """A document that finishes extraction re-runs validation of a submitted claim (extension point EP-03)."""
    with new_session() as db:
        claim = db.get(Claim, claim_id)
        if claim is None or claim.status not in WAITING:
            return
        docs = claim_documents(db, claim)
        if any(d.status in (DocStatus.queued, DocStatus.ocr_running, DocStatus.extracting) for d in docs):
            return
        validate(db, claim, None, "Re-validated after a new document was processed")
        db.commit()


def notify_patient(db: Session, claim: Claim, title: str, body: str | None) -> None:
    users = list(db.scalars(select(User).where(User.patient_id == claim.patient_id)))
    if claim.created_by and not any(u.id == claim.created_by for u in users):
        users.append(db.get(User, claim.created_by))
    for u in users:
        if u:
            db.add(Notification(user_id=u.id, title=title, body=body, link=f"/claims/{claim.id}"))
