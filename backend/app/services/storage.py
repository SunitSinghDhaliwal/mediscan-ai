"""Uploaded files, encrypted at rest. Content-addressed: data/files/ab/abcdef...bin (key = SHA-256)."""
from pathlib import Path

from ..config import get_settings
from ..security import get_cipher


def _path(sha256: str) -> Path:
    return get_settings().storage_dir / sha256[:2] / f"{sha256}.bin"


def save(sha256: str, data: bytes) -> None:
    path = _path(sha256)
    path.parent.mkdir(parents=True, exist_ok=True)
    # the hash is bound as associated data, so a file swapped onto another name fails to decrypt
    path.write_bytes(get_cipher().encrypt(data, aad=sha256.encode()))


def load(sha256: str) -> bytes:
    return get_cipher().decrypt(_path(sha256).read_bytes(), aad=sha256.encode())
