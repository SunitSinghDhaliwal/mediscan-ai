"""SHA-256 integrity: checked at upload against the browser's hash, re-checked on every read, and checkable for
the whole store by an admin. Also: a claim upload can't pull in another patient's document by its bytes."""
import hashlib

from app.config import get_settings
from conftest import unique_png, wait_for
from test_review_and_claims import make_claim, upload


def test_upload_with_matching_hash_is_accepted(client, clinician, ocr_dir):
    (ocr_dir / "hash_ok.md").write_text("text", encoding="utf-8")
    data = unique_png()
    r = client.post("/api/documents", headers=clinician, data={"sha256": hashlib.sha256(data).hexdigest().upper()},
                    files={"file": ("hash_ok.png", data, "image/png")})
    assert r.status_code == 201, r.text
    assert r.json()["sha256"] == hashlib.sha256(data).hexdigest()


def test_upload_with_wrong_hash_is_rejected_and_logged(client, clinician, admin):
    data = unique_png()
    r = client.post("/api/documents", headers=clinician, data={"sha256": hashlib.sha256(b"other").hexdigest()},
                    files={"file": ("changed.png", data, "image/png")})
    assert r.status_code == 422
    assert r.json()["detail"]["sha256"] == hashlib.sha256(data).hexdigest()
    assert not list(get_settings().storage_dir.rglob(f"{hashlib.sha256(data).hexdigest()}.bin"))  # nothing stored
    log = client.get("/api/audit", headers=admin).json()
    assert any(a["action"] == "upload_rejected" and a["detail"]["reason"] == "sha256_mismatch" for a in log)


def test_tampered_file_is_refused_and_found_by_the_check(client, clinician, admin, ocr_dir):
    doc = upload(client, clinician, ocr_dir, "tamper")
    path = next(get_settings().storage_dir.rglob(f"{doc['sha256']}.bin"))
    blob = bytearray(path.read_bytes())
    blob[-1] ^= 0xFF  # flip bits in the stored ciphertext
    path.write_bytes(bytes(blob))
    try:
        assert client.get(f"/api/documents/{doc['id']}/file", headers=clinician).status_code == 409
        r = client.post("/api/system/verify-files", headers=admin)
        assert r.status_code == 200
        assert doc["id"] in r.json()["mismatch"] and r.json()["ok"] >= 1
        assert client.post("/api/system/verify-files", headers=clinician).status_code == 403
    finally:
        blob[-1] ^= 0xFF
        path.write_bytes(bytes(blob))
    assert client.get(f"/api/documents/{doc['id']}/file", headers=clinician).status_code == 200


def test_claim_upload_cannot_link_another_patients_document(client, clinician, ocr_dir):
    other_pid = client.post("/api/patients", json={"full_name": "Someone Else"}, headers=clinician).json()["id"]
    theirs = unique_png()
    upload(client, clinician, ocr_dir, "theirs", data=theirs, patient_id=other_pid)
    _, cid, _ = make_claim(client, clinician, ocr_dir, "Claimant")
    r = client.post(f"/api/claims/{cid}/documents", headers=clinician,
                    files=[("files", ("copy.png", theirs, "image/png"))])
    assert r.status_code == 409
    assert "different patient" in r.text


def test_extraction_reports_stage_timings(client, clinician, ocr_dir):
    doc = upload(client, clinician, ocr_dir, "timed")
    doc = wait_for(client, clinician, doc["id"])
    assert {"preprocess", "ocr", "parse"} <= set(doc["extraction"]["timings"])
