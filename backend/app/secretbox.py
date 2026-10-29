"""Encrypts per-user secrets (their own Claude API key) at rest with Fernet (AES-128-CBC + HMAC).

The key is derived from SECRET_KEY, so changing SECRET_KEY makes stored Claude keys unreadable
(users then simply add theirs again in Settings)."""

import base64

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from .config import get_config


def _fernet() -> Fernet:
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b"text2video user secrets v1").derive(
        get_config().signing_key.encode()
    )
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt(plain: str) -> str:
    return _fernet().encrypt(plain.encode()).decode()


def decrypt(token: str | None) -> str | None:
    if not token:
        return None
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        return None
