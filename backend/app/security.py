"""Passwords (bcrypt), access tokens (JWT, HS256) and at-rest encryption (AES-256-GCM)."""
import base64
import datetime as dt
import os
from functools import lru_cache

import bcrypt
import jwt
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .config import get_settings

_NONCE = 12


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except ValueError:
        return False


def create_token(user_id: int, role: str) -> str:
    s = get_settings()
    now = dt.datetime.now(dt.timezone.utc)
    claims = {"sub": str(user_id), "role": role, "iat": now, "exp": now + dt.timedelta(minutes=s.token_minutes)}
    return jwt.encode(claims, s.secret_key.get_secret_value(), algorithm="HS256")


def decode_token(token: str) -> dict:
    """Raises jwt.PyJWTError if the token is invalid or expired."""
    return jwt.decode(token, get_settings().secret_key.get_secret_value(), algorithms=["HS256"])


class Cipher:
    """AES-256-GCM. Blob layout: 12-byte random nonce || ciphertext+tag."""

    def __init__(self, key: bytes):
        if len(key) != 32:
            raise ValueError("data key must be 32 bytes (AES-256)")
        self._aes = AESGCM(key)

    def encrypt(self, data: bytes, aad: bytes = b"") -> bytes:
        nonce = os.urandom(_NONCE)
        return nonce + self._aes.encrypt(nonce, data, aad)

    def decrypt(self, blob: bytes, aad: bytes = b"") -> bytes:
        return self._aes.decrypt(blob[:_NONCE], blob[_NONCE:], aad)


@lru_cache
def get_cipher() -> Cipher:
    return Cipher(base64.b64decode(get_settings().data_key.get_secret_value()))
