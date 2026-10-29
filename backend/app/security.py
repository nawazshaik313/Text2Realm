"""Passwords (Argon2id), access tokens (short-lived JWT) and opaque random tokens (refresh, password reset)."""

import hashlib
import re
import secrets
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from .config import get_config

_hasher = PasswordHasher()  # Argon2id with the library's current recommended cost
# A real hash of a random password: checked when the email is unknown, so a login takes as long either way.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))

EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$")
COMMON = {"password", "password1", "12345678", "123456789", "qwerty123", "iloveyou1", "letmein1", "abc12345"}


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def password_problems(password: str, email: str = "") -> list[str]:
    """Plain-language reasons a password is not allowed (empty list = fine)."""
    p = password or ""
    problems = []
    if len(p) < 8:
        problems.append("Use at least 8 characters")
    if len(p) > 128:
        problems.append("Use at most 128 characters")
    if not re.search(r"[A-Za-z]", p) or not re.search(r"\d", p):
        problems.append("Include at least one letter and one number")
    if p.lower() in COMMON or (email and p.lower() == normalize_email(email)):
        problems.append("This password is too easy to guess")
    return problems


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerificationError, InvalidHashError):
        return False


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    """Refresh and reset tokens are stored only as SHA-256: a copy of the database cannot be used to sign in."""
    return hashlib.sha256(token.encode()).hexdigest()


def make_access_token(user_id: str, token_version: int) -> str:
    cfg = get_config()
    now = datetime.now(UTC)
    claims = {
        "sub": user_id,
        "tv": token_version,
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=cfg.access_token_minutes),
    }
    return jwt.encode(claims, cfg.signing_key, algorithm="HS256")


def read_access_token(token: str) -> dict | None:
    """The claims, or None when the token is missing, forged or expired."""
    try:
        claims = jwt.decode(token, get_config().signing_key, algorithms=["HS256"], options={"require": ["exp", "sub"]})
    except jwt.PyJWTError:
        return None
    return claims if claims.get("type") == "access" else None


def as_utc(dt: datetime | None) -> datetime | None:
    """SQLite gives back naive datetimes; treat them as UTC so they compare with aware ones."""
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
