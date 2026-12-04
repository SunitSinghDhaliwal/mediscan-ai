"""Sign-off rules, claim permissions and multi-page documents through the API."""
import pymupdf
import pytest
from sqlalchemy import select, text

from app.cli import create_user
from app.db import get_engine, new_session
from app.models import Claim, ClaimStatus, ExtractedField, FieldStatus, Role
from conftest import PASSWORD, login, unique_png, wait_for


@pytest.fixture(scope="module")
def reviewer(client):
    create_user("rev@test.local", "Reviewer", Role.insurance_reviewer, PASSWORD)
    return login(client, "rev@test.local")


def upload(client, headers, ocr_dir, stem: str, data: bytes | None = None, patient_id: int | None = None) -> dict:
    (ocr_dir / f"{stem}.md").write_text("Some prepared text", encoding="utf-8")
    form = {"patient_id": str(patient_id)} if patient_id else {}
    r = client.post("/api/documents", headers=headers, data=form,
                    files={"file": (f"{stem}.png", data or unique_png(), "application/octet-stream")})
    assert r.status_code == 201, r.text
    return wait_for(client, headers, r.json()["id"])


def add_fields(doc_id: int, *fields: tuple[str, float]) -> list[int]:
    with new_session() as db:
        rows = [ExtractedField(document_id=doc_id, key=k, label=k, value="x", confidence=c, source="ocr",
                               status=FieldStatus.pending) for k, c in fields]
        db.add_all(rows)
        db.commit()
        return [r.id for r in rows]


def test_sign_off_needs_low_confidence_values_checked(client, clinician, ocr_dir):
    pid = client.post("/api/patients", json={"full_name": "Sign Off"}, headers=clinician).json()["id"]
    doc = upload(client, clinician, ocr_dir, "signoff", patient_id=pid)
    sure, unsure = add_fields(doc["id"], ("sure", 0.97), ("unsure", 0.42))

    r = client.post(f"/api/documents/{doc['id']}/approve", headers=clinician)
    assert r.status_code == 409
    assert r.json()["detail"]["fields"] == ["unsure"]

    r = client.patch(f"/api/documents/{doc['id']}/fields/{unsure}", headers=clinician,
                     json={"status": "corrected", "value": "fixed"})
    assert r.status_code == 200
    r = client.post(f"/api/documents/{doc['id']}/approve", headers=clinician)
    assert r.status_code == 200, r.text
    with new_session() as db:
        statuses = {f.key: f.status for f in db.scalars(select(ExtractedField).where(ExtractedField.document_id == doc["id"]))}
    assert statuses == {"sure": FieldStatus.accepted, "unsure": FieldStatus.corrected}


def test_rejected_low_confidence_value_allows_sign_off(client, clinician, ocr_dir):
    pid = client.post("/api/patients", json={"full_name": "Reject Me"}, headers=clinician).json()["id"]
    doc = upload(client, clinician, ocr_dir, "rejectme", patient_id=pid)
    (unsure,) = add_fields(doc["id"], ("smudged", 0.3))
    client.patch(f"/api/documents/{doc['id']}/fields/{unsure}", headers=clinician, json={"status": "rejected"})
    assert client.post(f"/api/documents/{doc['id']}/approve", headers=clinician).status_code == 200


def make_claim(client, clinician, ocr_dir, name: str) -> tuple[int, int, int]:
    pid = client.post("/api/patients", json={"full_name": name}, headers=clinician).json()["id"]
    doc = upload(client, clinician, ocr_dir, f"claimdoc_{pid}", patient_id=pid)
    claim = client.post("/api/claims", json={"patient_id": pid}, headers=clinician).json()
    r = client.post(f"/api/claims/{claim['id']}/attach-existing", json=[doc["id"]], headers=clinician)
    assert r.status_code == 200, r.text
    return pid, claim["id"], doc["id"]


def set_status(claim_id: int, status: ClaimStatus) -> None:
    with new_session() as db:
        db.get(Claim, claim_id).status = status
        db.commit()


def test_reviewer_cannot_change_a_claims_papers(client, clinician, reviewer, ocr_dir):
    pid, cid, did = make_claim(client, clinician, ocr_dir, "Claim Owner")
    set_status(cid, ClaimStatus.docs_requested)  # visible to reviewers, still editable by the patient's side
    assert client.get(f"/api/claims/{cid}", headers=reviewer).status_code == 200
    assert client.delete(f"/api/claims/{cid}/documents/{did}", headers=reviewer).status_code == 409
    assert client.post(f"/api/claims/{cid}/attach-existing", json=[did], headers=reviewer).status_code == 409

    r = client.delete(f"/api/claims/{cid}/documents/{did}", headers=clinician)
    assert r.status_code == 200
    assert client.delete(f"/api/claims/{cid}/documents/{did}", headers=clinician).status_code == 404


def test_claim_paper_changes_are_audited(client, clinician, ocr_dir):
    pid, cid, did = make_claim(client, clinician, ocr_dir, "Audit Claim")
    client.delete(f"/api/claims/{cid}/documents/{did}", headers=clinician)
    with get_engine().connect() as conn:
        actions = set(conn.execute(text("select action from audit_log where entity='claim' and entity_id=:i"),
                                   {"i": cid}).scalars())
    assert {"attach_existing_documents", "detach_document"} <= actions


def test_page_image_stacks_every_pdf_page(client, clinician, ocr_dir):
    pdf = pymupdf.open()
    for _ in range(2):
        pdf.new_page(width=300, height=400)
    doc = upload(client, clinician, ocr_dir, "twopages", data=pdf.tobytes())
    assert doc["content_type"] == "application/pdf"
    r = client.get(f"/api/documents/{doc['id']}/page", headers=clinician)
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    import cv2
    import numpy as np
    img = cv2.imdecode(np.frombuffer(r.content, np.uint8), cv2.IMREAD_COLOR)
    assert img.shape[0] > 2 * img.shape[1]  # two portrait pages, one under the other


def test_intake_tick_boxes_reach_the_record(client, clinician, ocr_dir):
    from app.models import DocType, Document
    pid = client.post("/api/patients", json={"full_name": "Tick Boxes"}, headers=clinician).json()["id"]
    doc = upload(client, clinician, ocr_dir, "intake_ticks", patient_id=pid)
    with new_session() as db:
        d = db.get(Document, doc["id"])
        d.doc_type = DocType.intake
        d.extraction = {**(d.extraction or {}), "fields": {
            "conditions": {"value": ["Hypertension", "Stroke"], "conf": 0.99, "options": []},
            "has_allergies": {"value": "No", "conf": 0.99, "options": []}}}
        db.add_all([ExtractedField(document_id=d.id, key="conditions", value=["Hypertension", "Stroke"],
                                   confidence=0.99, source="ocr", status=FieldStatus.pending),
                    ExtractedField(document_id=d.id, key="has_allergies", value="No", confidence=0.99,
                                   source="ocr", status=FieldStatus.pending)])
        db.commit()
    assert client.post(f"/api/documents/{doc['id']}/approve", headers=clinician).status_code == 200
    record = client.get(f"/api/patients/{pid}", headers=clinician).json()
    assert sorted(dx["description"] for dx in record["diagnoses"]) == ["Hypertension", "Stroke"]
    # "No" on "Do you have allergies?" records the allergy status, so no "Allergy status unknown" alert
    assert not any(a["title"] == "Allergy status unknown" for a in record["alerts"])
