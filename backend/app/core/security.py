"""Password hashing, JWT access tokens, opaque token helpers."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import get_settings

_ph = PasswordHasher()  # argon2id, library defaults (OWASP-compliant parameters)
_ISSUER = "scamshield-kz"
_AUDIENCE = "scamshield-web"
# Pre-computed hash used to equalise timing when the account does not exist.
_DUMMY_HASH = _ph.hash("dummy-password-for-timing")


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        ok = _ph.verify(password_hash or _DUMMY_HASH, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False
    return bool(ok and password_hash is not None)


async def hash_password_async(password: str) -> str:
    """argon2 takes ~0.5 s of CPU; run it off the event loop so other requests keep flowing."""
    return await asyncio.to_thread(hash_password, password)


async def verify_password_async(password: str, password_hash: str | None) -> bool:
    return await asyncio.to_thread(verify_password, password, password_hash)


def needs_rehash(password_hash: str) -> bool:
    return _ph.check_needs_rehash(password_hash)


def utcnow() -> datetime:
    return datetime.now(UTC)


def create_access_token(user_id: uuid.UUID, session_id: uuid.UUID) -> str:
    s = get_settings()
    now = utcnow()
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "sid": str(session_id),
        "iss": _ISSUER,
        "aud": _AUDIENCE,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=s.access_token_minutes)).timestamp()),
        "typ": "access",
    }
    return jwt.encode(payload, s.secret_key, algorithm="HS256")


def decode_access_token(token: str) -> dict[str, Any] | None:
    try:
        data = jwt.decode(
            token,
            get_settings().secret_key,
            algorithms=["HS256"],
            audience=_AUDIENCE,
            issuer=_ISSUER,
            options={"require": ["exp", "sub", "sid"]},
        )
    except jwt.PyJWTError:
        return None
    return data if data.get("typ") == "access" else None


def new_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def sha256_hex(value: str | bytes) -> str:
    if isinstance(value, str):
        value = value.encode()
    return hashlib.sha256(value).hexdigest()


def hmac_hex(secret: str, value: str | bytes) -> str:
    if isinstance(value, str):
        value = value.encode()
    return hmac.new(secret.encode(), value, hashlib.sha256).hexdigest()


def constant_time_eq(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


def hash_ip(ip: str | None) -> str | None:
    if not ip:
        return None
    return hmac_hex(get_settings().secret_key, ip)[:32]


_COMMON = {
    "password123",
    "qwerty12345",
    "1234567890a",
    "parol123456",
    "admin12345",
    "qwertyuiop1",
    "password1234",
    "iloveyou123",
    "kazakhstan1",
    "almaty12345",
}


def validate_password_strength(password: str) -> str | None:
    """Return an error code or None. Policy: 10-128 chars, letters and digits, not a common password."""
    if len(password) < 10:
        return "password_too_short"
    if len(password) > 128:
        return "password_too_long"
    if not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
        return "password_too_weak"
    if password.lower() in _COMMON:
        return "password_too_common"
    return None
