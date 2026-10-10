from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]  # repository root


class Settings(BaseSettings):
    """Read from MEDISCAN_* environment variables or the repo-root .env (see scripts/init_env.py)."""

    model_config = SettingsConfigDict(env_file=ROOT / ".env", env_prefix="MEDISCAN_", extra="ignore")

    database_url: str = "postgresql+psycopg://mediscan:mediscan@localhost:5432/mediscan"
    secret_key: SecretStr  # signs JWTs
    data_key: SecretStr  # base64, 32 bytes: AES-256-GCM key for PHI columns and stored files
    token_minutes: int = 8 * 60

    storage_dir: Path = ROOT / "data" / "files"
    max_upload_mb: int = 25

    # "http": call ocr_server/ on the GPU machine.  "files": read pre-OCR'd text from ocr_samples_dir
    # (named after the upload, e.g. P001_prescription_1.png -> P001_prescription_1.md) - for laptops.
    ocr_backend: Literal["http", "files"] = "files"
    ocr_url: str = "http://127.0.0.1:8001"
    ocr_timeout_s: float = 900
    ocr_samples_dir: Path = ROOT / "samples" / "ocr"

    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
