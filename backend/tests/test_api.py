from sqlalchemy import text

from app.config import get_settings
from app.db import get_engine
from conftest import PASSWORD, login, unique_png, wait_for


def test_login_rejects_wrong_password(client):
    r = client.post("/api/auth/login", data={"username": "doc@test.local", "password": "nope-nope"})
    assert r.status_code == 401


def test_requires_token(client):
    assert client.get("/api/patients").status_code == 401


def test_only_admin_creates_users(client, clinician):
    body = {"email": "x@test.local", "full_name": "X", "password": PASSWORD, "role": "clinician"}
    assert client.post("/api/users", json=body, headers=clinician).status_code == 403


def test_patient_names_are_encrypted_but_searchable(client, clinician):
    r = client.post("/api/patients", json={"full_name": "Harpreet Kaur Sandhu", "dob": "1984-03-12"},
                    headers=clinician)
    assert r.status_code == 201
    patient = r.json()
    assert patient["mrn"] == f"MS{patient['id']:06d}"

    found = client.get("/api/patients", params={"q": "kaur sandhu"}, headers=clinician).json()
    assert [p["id"] for p in found] == [patient["id"]]

    with get_engine().connect() as conn:
        raw = conn.execute(text("select full_name, dob from patients where id = :i"), {"i": patient["id"]}).one()
    assert b"Harpreet" not in raw[0] and b"1984" not in raw[1]


def test_patient_account_sees_only_own_record(client, admin, clinician):
    mine = client.post("/api/patients", json={"full_name": "Aman Gill"}, headers=clinician).json()
    other = client.post("/api/patients", json={"full_name": "Riya Mehta"}, headers=clinician).json()
    r = client.post("/api/users", headers=admin, json={
        "email": "aman@test.local", "full_name": "Aman Gill", "password": PASSWORD,
        "role": "patient", "patient_id": mine["id"]})
    assert r.status_code == 201, r.text
    me = login(client, "aman@test.local")

    assert client.get("/api/patients/me", headers=me).json()["patient"]["id"] == mine["id"]
    assert client.get(f"/api/patients/{mine['id']}", headers=me).status_code == 200
    assert client.get(f"/api/patients/{other['id']}", headers=me).status_code == 404
    assert client.get("/api/patients", headers=me).status_code == 403
    assert client.get("/api/documents", headers=me).status_code == 403


def test_upload_runs_ocr_and_dedupes(client, clinician, ocr_dir):
    (ocr_dir / "rx_001.md").write_text("<table><tr><td>Name: Test</td></tr></table>", encoding="utf-8")
    data = unique_png()
    r = client.post("/api/documents", headers=clinician, files={"file": ("rx_001.png", data, "image/png")})
    assert r.status_code == 201, r.text
    doc = wait_for(client, clinician, r.json()["id"])
    assert doc["status"] == "needs_review"
    assert "Name: Test" in doc["ocr_text"]
    assert doc["content_type"] == "image/png"

    again = client.post("/api/documents", headers=clinician, files={"file": ("copy.png", data, "image/png")})
    assert again.status_code == 409
    assert again.json()["detail"]["document_id"] == doc["id"]

    # stored encrypted, served decrypted
    stored = next(get_settings().storage_dir.rglob(f"{doc['sha256']}.bin")).read_bytes()
    assert data not in stored
    assert client.get(f"/api/documents/{doc['id']}/file", headers=clinician).content == data


def test_rejects_non_documents(client, clinician):
    r = client.post("/api/documents", headers=clinician, files={"file": ("x.png", b"MZ\x90\x00 not an image", "image/png")})
    assert r.status_code == 415


def test_failed_ocr_is_recorded_and_retryable(client, clinician, ocr_dir):
    r = client.post("/api/documents", headers=clinician, files={"file": ("missing.png", unique_png(), "image/png")})
    doc = wait_for(client, clinician, r.json()["id"])
    assert doc["status"] == "failed" and "missing.md" in doc["error"]

    (ocr_dir / "missing.md").write_text("now present", encoding="utf-8")
    assert client.post(f"/api/documents/{doc['id']}/retry", headers=clinician).status_code == 200
    assert wait_for(client, clinician, doc["id"])["status"] == "needs_review"


def test_websocket_streams_status(client, clinician, ocr_dir):
    token = clinician["Authorization"].split()[1]
    (ocr_dir / "ws_doc.md").write_text("x", encoding="utf-8")
    with client.websocket_connect(f"/api/ws?token={token}") as ws:
        doc_id = client.post("/api/documents", headers=clinician,
                             files={"file": ("ws_doc.png", unique_png(), "image/png")}).json()["id"]
        seen = []
        while "needs_review" not in seen:
            event = ws.receive_json()
            if event["id"] == doc_id:
                seen.append(event["status"])
    assert seen[0] == "queued" and "ocr_running" in seen


def test_audit_log_records_views(client, clinician):
    pid = client.post("/api/patients", json={"full_name": "Audit Me"}, headers=clinician).json()["id"]
    client.get(f"/api/patients/{pid}", headers=clinician)
    with get_engine().connect() as conn:
        n = conn.execute(text("select count(*) from audit_log where action='view_patient' and entity_id=:i"),
                         {"i": pid}).scalar()
    assert n == 1
