"""Load the demo: users for every role, patients with processed and reviewed histories, and insurance
claims in every state. From backend/:

    python -m app.seed --data ../data/synthetic [--patients 10] [--claims 12] [--reset]

Documents go through the real pipeline (OCR + extraction; GPU results from ocr_cache/ when present).
Demo logins (password for all: mediscan123):
    admin@mediscan.local, doctor@mediscan.local, reviewer@mediscan.local, patient@mediscan.local
    (the first claim's patient), and <first name>@patient.local for the clinical demo patients
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import random
import time
from pathlib import Path

from sqlalchemy import select

from .config import get_settings
from .db import Base, get_engine, init_db, new_session
from .models import (Claim, ClaimDocument, ClaimEvent, ClaimStatus, DocStatus, DocType, Document, FieldStatus, Patient,
                     Role, User)
from .security import hash_password
from .services import claims as claim_svc
from .services import records, storage
from .services.ocr import MediscanEngine

PASSWORD = "mediscan123"


def user(db, email: str, name: str, role: Role, patient_id: int | None = None) -> User:
    u = db.scalar(select(User).where(User.email == email))
    if u is None:
        u = User(email=email, full_name=name, role=role, patient_id=patient_id, password_hash=hash_password(PASSWORD))
        db.add(u)
        db.flush()
    return u


def ingest(db, eng: MediscanEngine, path: Path, uploader: User, patient: Patient | None) -> Document:
    data = path.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    doc = db.scalar(select(Document).where(Document.sha256 == sha))
    if doc is not None:
        return doc
    storage.save(sha, data)
    doc = Document(patient_id=patient.id if patient else None, uploaded_by=uploader.id, filename=path.name,
                   content_type="image/jpeg", size_bytes=len(data), sha256=sha, doc_type=DocType.unknown,
                   status=DocStatus.extracting)
    db.add(doc)
    db.flush()
    result = eng.extract(data, path.name)
    records.store_extraction(db, doc, result, get_settings().review_threshold)
    if doc.patient_id is None:
        p, note = records.match_patient(db, doc)
        doc.match_note = note
        doc.patient_id = p.id if p else None
    doc.status = DocStatus.needs_review
    return doc


def approve(db, doc: Document, reviewer: User) -> None:
    """Demo history: stands in for a doctor who already checked this paper (the API's sign-off insists that
    low-confidence values are checked one by one; the seed skips that so the record has a past)."""
    for f in doc.fields:
        if f.status == FieldStatus.pending:
            f.status = FieldStatus.accepted
    doc.status = DocStatus.approved
    doc.reviewed_by, doc.reviewed_at = reviewer.id, dt.datetime.now(dt.timezone.utc)
    records.apply_to_record(db, doc)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, default=Path(__file__).resolve().parents[2] / "demo" / "data")
    ap.add_argument("--patients", type=int, default=6)
    ap.add_argument("--claims", type=int, default=12)
    ap.add_argument("--forms", type=int, default=6)
    ap.add_argument("--reset", action="store_true", help="drop all tables first")
    ap.add_argument("--if-empty", action="store_true",
                    help="do nothing when the database already has users (what run_demo uses on a normal start)")
    args = ap.parse_args()
    if args.reset:
        Base.metadata.drop_all(get_engine())
    init_db()
    if args.if_empty and not args.reset:
        with new_session() as db:
            if db.scalar(select(User.id).limit(1)) is not None:
                print("Database already has data - not loading the demo again (use --reset to start over).")
                return
    eng = MediscanEngine()
    print("OCR engine:", eng.status()["active_engine"], "| cached GPU results:", eng.status()["cached_gpu_results"])
    rng = random.Random(7)
    t0 = time.time()
    manifest = json.loads((args.data / "manifest.json").read_text())
    with new_session() as db:
        admin = user(db, "admin@mediscan.local", "Admin", Role.admin)
        doctor = user(db, "doctor@mediscan.local", "Dr. Navneet Kaur", Role.clinician)
        user(db, "reviewer@mediscan.local", "Rohit Bansal (Claims)", Role.insurance_reviewer)
        user(db, "reviewer2@mediscan.local", "Anita Gill (Claims)", Role.insurance_reviewer)
        db.commit()

        # ---- patients with clinical histories -------------------------------------------------------
        for row in manifest["clinical"][: args.patients]:
            p = next((x for x in db.scalars(select(Patient)) if x.full_name == row["name"]), None)
            if p is None:
                p = Patient(mrn="tmp", full_name=row["name"], dob=row["dob"], sex=row["sex"], phone=row.get("phone"),
                            created_by=doctor.id)
                db.add(p)
                db.flush()
                p.mrn = f"MS{p.id:06d}"
                first = row["name"].split()[0].lower()
                user(db, f"{first}@patient.local", row["name"], Role.patient, p.id)
            docs = sorted(row["documents"], key=lambda f: (0 if "intake" in f else 1, f))
            for i, fname in enumerate(docs):
                d = ingest(db, eng, args.data / "clinical" / fname, doctor, p)
                d.patient_id = p.id
                # leave the newest document of a few patients waiting in the review queue
                if not (i == len(docs) - 1 and p.id % 3 == 0):
                    approve(db, d, doctor)
            db.commit()
            print(f"patient {p.mrn} {p.full_name:<22} {len(docs)} docs  ({time.time() - t0:.0f}s)")

        # ---- a few encounter forms, unassigned (shows matching / create-patient flow) ------------------
        for fid in [r["id"] for r in manifest.get("forms", [])][: args.forms]:
            ingest(db, eng, args.data / "forms" / f"{fid}.jpg", doctor, None)
        db.commit()

        # ---- insurance claims ------------------------------------------------------------------------
        claim_dirs = sorted((args.data / "claims").glob("C*"))[: args.claims]
        for k, cdir in enumerate(claim_dirs):
            truth = json.loads((cdir / "truth.json").read_text())
            pt = truth["patient"]
            p = next((x for x in db.scalars(select(Patient)) if x.full_name == pt["name"] and x.dob == pt["dob"]), None)
            if p is None:
                p = Patient(mrn="tmp", full_name=pt["name"], dob=pt["dob"], sex=pt["sex"], phone=pt["phone"],
                            created_by=admin.id)
                db.add(p)
                db.flush()
                p.mrn = f"MS{p.id:06d}"
                # the first claim's patient gets the easy demo login (their claim is waiting on a paper)
                email = "patient@mediscan.local" if k == 0 else f"{pt['name'].split()[0].lower()}.{p.id}@patient.local"
                user(db, email, pt["name"], Role.patient, p.id)
            c = Claim(claim_no="tmp", patient_id=p.id, created_by=admin.id, claim_type="reimbursement")
            db.add(c)
            db.flush()
            c.claim_no = f"CLM-2026-{c.id:04d}"
            db.add(ClaimEvent(claim_id=c.id, status="draft", note="Claim opened by patient"))
            for d in truth["documents"]:
                doc = ingest(db, eng, cdir / d["file"], admin, p)
                doc.patient_id = p.id
                c.documents.append(ClaimDocument(document_id=doc.id))
            db.flush()
            last = k == len(claim_dirs) - 1
            if not last:  # the last claim stays a draft so the demo can submit it live
                claim_svc.validate(db, c, None, "Submitted by patient")
                reviewer = db.scalar(select(User).where(User.email == "reviewer@mediscan.local"))
                # decide some older clean claims so the queue has history
                if c.status == ClaimStatus.under_review and not c.flagged and k % 3 == 0:
                    c.status, c.reviewer_id = ClaimStatus.approved, reviewer.id
                    c.approved_amount, c.decided_at = c.admissible_amount, dt.datetime.now(dt.timezone.utc)
                    c.decision_note = "All documents verified."
                    db.add(ClaimEvent(claim_id=c.id, user_id=reviewer.id, status="approved", note=c.decision_note, score=c.score))
            db.commit()
            print(f"claim {c.claim_no} {c.status.value:<14} score {c.score}  planted {truth['problems']}  ({time.time() - t0:.0f}s)")
    print(f"done in {time.time() - t0:.0f}s. Logins: admin@ / doctor@ / reviewer@mediscan.local, password {PASSWORD}")


if __name__ == "__main__":
    main()
