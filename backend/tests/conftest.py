import base64
import os
import secrets
import tempfile
import time
from pathlib import Path

import pytest

# configure before the app reads its settings (they are cached on first use)
TMP = Path(tempfile.mkdtemp(prefix="mediscan-test-"))
os.environ.update({
    # set TEST_DATABASE_URL to run against an empty Postgres database instead of SQLite
    "MEDISCAN_DATABASE_URL": os.environ.get("TEST_DATABASE_URL", f"sqlite:///{TMP / 'test.db'}"),
    "MEDISCAN_SECRET_KEY": secrets.token_urlsafe(32),
    "MEDISCAN_DATA_KEY": base64.b64encode(secrets.token_bytes(32)).decode(),
    "MEDISCAN_STORAGE_DIR": str(TMP / "files"),
    "MEDISCAN_OCR_BACKEND": "files",
    "MEDISCAN_OCR_SAMPLES_DIR": str(TMP / "ocr"),
})
(TMP / "ocr").mkdir()

from fastapi.testclient import TestClient  # noqa: E402

from app.cli import create_user  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Role  # noqa: E402

PASSWORD = "correct-horse-9"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


@pytest.fixture(scope="session")
def client():
    init_db()
    create_user("admin@test.local", "Admin", Role.admin, PASSWORD)
    create_user("doc@test.local", "Dr Test", Role.clinician, PASSWORD)
    with TestClient(app) as c:
        yield c


def login(client: TestClient, email: str) -> dict[str, str]:
    r = client.post("/api/auth/login", data={"username": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def admin(client):
    return login(client, "admin@test.local")


@pytest.fixture(scope="session")
def clinician(client):
    return login(client, "doc@test.local")


@pytest.fixture
def ocr_dir() -> Path:
    return TMP / "ocr"


def unique_png() -> bytes:
    return PNG + secrets.token_bytes(16)  # distinct SHA-256 per upload


def wait_for(client: TestClient, headers: dict, doc_id: int, timeout: float = 10) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        doc = client.get(f"/api/documents/{doc_id}", headers=headers).json()
        if doc["status"] not in ("queued", "ocr_running", "extracting"):
            return doc
        time.sleep(0.05)
    raise AssertionError(f"document {doc_id} still {doc['status']}")
