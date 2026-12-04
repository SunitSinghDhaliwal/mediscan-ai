"""Notifications, audit log and system status (which OCR engine is live)."""
from fastapi import APIRouter, Request
from sqlalchemy import func, select

from ..deps import Admin, CurrentUser, Db
from ..models import AuditLog, Claim, ClaimStatus, DocStatus, Document, Notification, Patient, User

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/notifications")
def notifications(db: Db, user: CurrentUser) -> list[dict]:
    rows = db.scalars(select(Notification).where(Notification.user_id == user.id).order_by(Notification.at.desc()).limit(50))
    return [{"id": n.id, "at": n.at.isoformat(), "title": n.title, "body": n.body, "link": n.link, "read": n.read}
            for n in rows]


@router.post("/notifications/read")
def mark_read(db: Db, user: CurrentUser) -> dict:
    for n in db.scalars(select(Notification).where(Notification.user_id == user.id, Notification.read.is_(False))):
        n.read = True
    db.commit()
    return {"ok": True}


@router.get("/system/status")
def system_status(request: Request, db: Db, user: CurrentUser) -> dict:
    eng = request.app.state.jobs.ocr
    count = lambda q: db.scalar(select(func.count()).select_from(q.subquery()))  # noqa: E731
    return {"ocr": eng.status(),
            "counts": {"patients": count(select(Patient.id)), "documents": count(select(Document.id)),
                       "needs_review": count(select(Document.id).where(Document.status == DocStatus.needs_review)),
                       "processing": count(select(Document.id).where(Document.status.in_(
                           [DocStatus.queued, DocStatus.ocr_running, DocStatus.extracting]))),
                       "claims_under_review": count(select(Claim.id).where(Claim.status == ClaimStatus.under_review)),
                       "users": count(select(User.id))}}


@router.post("/system/verify-files")
def verify_files(db: Db, admin: Admin) -> dict:
    """Re-hash every stored file and compare it with the SHA-256 recorded at upload (NFR: integrity)."""
    from ..deps import audit
    from ..services import storage

    result: dict[str, list[int]] = {"ok": [], "missing": [], "mismatch": []}
    for doc_id, sha in db.execute(select(Document.id, Document.sha256)):
        result[storage.verify(sha)].append(doc_id)
    audit(db, admin, "verify_files", None, None, ok=len(result["ok"]), missing=len(result["missing"]),
          mismatch=len(result["mismatch"]))
    db.commit()
    return {"checked": sum(map(len, result.values())), "ok": len(result["ok"]),
            "missing": result["missing"], "mismatch": result["mismatch"]}


@router.get("/audit")
def audit_log(db: Db, admin: Admin, limit: int = 200) -> list[dict]:
    rows = db.scalars(select(AuditLog).order_by(AuditLog.at.desc()).limit(min(limit, 1000)))
    names = {u.id: u.full_name for u in db.scalars(select(User))}
    return [{"id": a.id, "at": a.at.isoformat(), "user": names.get(a.user_id, "-"), "action": a.action,
             "entity": a.entity, "entity_id": a.entity_id, "detail": a.detail} for a in rows]


@router.get("/system/rules")
def policy_rules(user: CurrentUser) -> dict:
    """The claim rules MediScan checks, so reviewers can see exactly what drives each finding."""
    from mediscan.insurance import rules as R
    return {
        "initial_waiting_days": R.INITIAL_WAITING_DAYS, "ped_waiting_months": R.PED_WAITING_MONTHS,
        "specific_waiting": [{"icd_prefix": k, "condition": v[0], "months": v[1]} for k, v in R.SPECIFIC_WAITING.items()],
        "exclusions": [{"icd_prefix": k, "reason": v} for k, v in R.EXCLUDED_ICD.items()],
        "non_payable": sorted(R.NON_PAYABLE), "room_categories": R.ROOM_CATEGORIES,
        "required_docs": [{"type": t, "label": R.DOC_LABELS.get(t, t)} for t in sorted({d for v in R.REQUIRED_DOCS.values() for d in v})],
        "plans": [{"insurer": p.insurer, "product": p.product, "sum_insured": p.sum_insured, "room_rent": p.room_rent,
                   "room_cap": p.room_cap_per_day(), "copay_pct": p.copay_pct} for p in R.PLANS],
    }
