from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]  # repository root


class Settings(BaseSettings):
    """Read from MEDISCAN_* environment variables or the repo-root .env (see scripts/init_env.py)."""

    model_config = SettingsConfigDict(env_file=ROOT / ".env", env_prefix="MEDISCAN_", extra="ignore")

    # SQLite by default so a laptop needs nothing installed; set a postgresql+psycopg:// URL for Postgres
    database_url: str = f"sqlite:///{ROOT / 'data' / 'mediscan.db'}"
    secret_key: SecretStr  # signs JWTs
    data_key: SecretStr  # base64, 32 bytes: AES-256-GCM key for PHI columns and stored files
    token_minutes: int = 8 * 60

    storage_dir: Path = ROOT / "data" / "files"
    max_upload_mb: int = 25

    # "auto": Unlimited-OCR (ocr_server/ at ocr_url) when it answers, otherwise Tesseract on the CPU.
    # "unlimited" / "tesseract" force one engine. "http" is the old name for "unlimited".
    ocr_backend: Literal["auto", "unlimited", "tesseract", "http", "files"] = "auto"
    ocr_url: str = "http://127.0.0.1:8001"
    # seconds to wait for one page from the GPU server before Tesseract reads it instead ("auto" mode).
    # Keep it above the server's OCR_MAX_SECONDS (default 180), which caps the model's generation time.
    ocr_timeout_s: float = 300
    ocr_samples_dir: Path = ROOT / "samples" / "ocr"
    # earlier Unlimited-OCR outputs (<sha256>.json) - lets a laptop show GPU results for known files
    ocr_cache_dir: Path = ROOT / "ocr_cache" / "unlimited"
    review_threshold: float = 0.80  # fields below this confidence are highlighted for review

    # optional BioClinicalBERT check of drug / allergy / diagnosis terms. Runs on this computer and loads the
    # model from local files only (download it once: python scripts/fetch_models.py); nothing is sent anywhere.
    # Needs `pip install -r requirements-ai.txt`.
    clinical_bert: bool = False
    clinical_bert_model: str = "emilyalsentzer/Bio_ClinicalBERT"  # or a folder holding the model

    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
