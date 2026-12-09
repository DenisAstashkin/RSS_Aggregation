"""Password hashing and JWT helpers for authentication."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from jose import jwt
from passlib.context import CryptContext

from app.core.config import settings

_password_context: CryptContext = CryptContext(
    schemes=["bcrypt_sha256", "bcrypt"], deprecated="auto"
)
_ALLOWED_HMAC_ALGORITHMS: frozenset[str] = frozenset({"HS256", "HS384", "HS512"})


def get_password_hash(password: str) -> str:
    """Return a bcrypt hash for a plaintext password."""
    return _password_context.hash(password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Compare a plaintext password with its stored bcrypt hash."""
    try:
        return _password_context.verify(plain_password, password_hash)
    except (ValueError, TypeError):
        return False


def _get_jwt_settings() -> tuple[str, str]:
    """Return a configured strong HMAC key and an allowed algorithm."""
    secret_key: str = settings.SECRET_KEY
    algorithm: str = settings.ALGORITHM
    if secret_key == "unknown" or len(secret_key.encode("utf-8")) < 32:
        raise RuntimeError("Set SECRET_KEY to a random value of at least 32 bytes")
    if algorithm not in _ALLOWED_HMAC_ALGORITHMS:
        raise RuntimeError("ALGORITHM must be one of HS256, HS384, or HS512")
    return secret_key, algorithm


def create_access_token(subject: int | str) -> str:
    """Create a signed access token whose subject is a user ID."""
    secret_key: str
    algorithm: str
    secret_key, algorithm = _get_jwt_settings()
    now: datetime = datetime.now(timezone.utc)
    expires_in_minutes: int = settings.ACCESS_TOKEN_EXPIRE_MINUTES
    if expires_in_minutes <= 0:
        raise RuntimeError("ACCESS_TOKEN_EXPIRE_MINUTES must be positive")
    expires_at: datetime = now + timedelta(minutes=expires_in_minutes)
    payload: dict[str, Any] = {
        "sub": str(subject),
        "iat": now,
        "exp": expires_at,
        "type": "access",
    }
    token: str = jwt.encode(payload, secret_key, algorithm=algorithm)
    return token


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate a signed, unexpired access token."""
    secret_key: str
    algorithm: str
    secret_key, algorithm = _get_jwt_settings()
    payload: dict[str, Any] = jwt.decode(
        token,
        secret_key,
        algorithms=[algorithm],
        options={"require_exp": True, "require_iat": True, "require_sub": True},
    )
    if payload.get("type") != "access":
        raise jwt.JWTError("Token is not an access token")
    return payload
