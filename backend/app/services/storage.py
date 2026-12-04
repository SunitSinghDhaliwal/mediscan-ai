"""Uploaded files, encrypted at rest. Content-addressed: data/files/ab/abcdef...bin (key = SHA-256).

Integrity: the SHA-256 is computed at upload (and compared with the one the browser computed, when it sent
one), and every read re-hashes the decrypted file and compares it with the stored hash. AES-GCM's tag already
catches a modified file; the hash check also catches a file stored under the wrong name."""
import hashlib
from pathlib import Path

from cryptography.exceptions import InvalidTag

from ..config import get_settings
from ..security import get_cipher


class IntegrityError(RuntimeError):
    """A stored file no longer matches its SHA-256 (or can't be decrypted)."""


def _path(sha256: str) -> Path:
    return get_settings().storage_dir / sha256[:2] / f"{sha256}.bin"


def save(sha256: str, data: bytes) -> None:
    path = _path(sha256)
    path.parent.mkdir(parents=True, exist_ok=True)
    # the hash is bound as associated data, so a file swapped onto another name fails to decrypt
    path.write_bytes(get_cipher().encrypt(data, aad=sha256.encode()))


def load(sha256: str) -> bytes:
    """The decrypted file. Raises IntegrityError if it was altered, FileNotFoundError if it is gone."""
    try:
        data = get_cipher().decrypt(_path(sha256).read_bytes(), aad=sha256.encode())
    except InvalidTag as e:
        raise IntegrityError(f"stored file {sha256[:12]}... failed decryption (modified, or a different key)") from e
    if hashlib.sha256(data).hexdigest() != sha256:
        raise IntegrityError(f"stored file {sha256[:12]}... does not match its SHA-256")
    return data


def verify(sha256: str) -> str:
    """'ok', 'missing' or 'mismatch' - for the admin integrity check."""
    try:
        load(sha256)
    except FileNotFoundError:
        return "missing"
    except IntegrityError:
        return "mismatch"
    return "ok"
