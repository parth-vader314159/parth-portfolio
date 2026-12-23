"""Password hashing and signed session cookies for the admin area."""
from __future__ import annotations

import hashlib
import hmac
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from app.config import settings

_hasher = PasswordHasher()

COOKIE_NAME = "ps_admin"
_ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        _hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError, ValueError):
        return False
    return True


def needs_rehash(password_hash: str) -> bool:
    try:
        return _hasher.check_needs_rehash(password_hash)
    except (InvalidHashError, ValueError):
        return True


def _stamp(password_hash: str) -> str:
    """Ties a session to the password it was opened with."""
    return hashlib.sha256(password_hash.encode()).hexdigest()[:24]


def create_access_token(subject: str | int, password_hash: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(subject),
        "pw": _stamp(password_hash),
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_ttl_minutes),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=_ALGORITHM)


def session_matches(token_stamp: str, password_hash: str) -> bool:
    """False once the password has changed, which signs every device out."""
    return hmac.compare_digest(token_stamp, _stamp(password_hash))


def decode_access_token(token: str) -> tuple[int, str] | None:
    """The admin's id and password stamp, or None if invalid or expired."""
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[_ALGORITHM])
        return int(payload["sub"]), str(payload["pw"])
    except (jwt.PyJWTError, KeyError, TypeError, ValueError):
        return None
