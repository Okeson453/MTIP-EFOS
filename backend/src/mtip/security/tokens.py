"""JWT issuance and verification."""

from __future__ import annotations

import secrets
from datetime import timedelta
from typing import Any

import jwt

from mtip.config import Settings
from mtip.core.errors import AuthenticationError
from mtip.core.time import utcnow


def create_access_token(
    *,
    settings: Settings,
    subject: str,
    roles: list[str],
    extra: dict[str, Any] | None = None,
    ttl_seconds: int | None = None,
    jti: str | None = None,
    token_use: str = "access",  # noqa: S107
) -> str:
    now = utcnow()
    lifetime = ttl_seconds if ttl_seconds is not None else settings.access_token_ttl_seconds
    payload: dict[str, Any] = {
        "sub": subject,
        "roles": roles,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=lifetime)).timestamp()),
        "iss": "mtip",
        "jti": jti or secrets.token_urlsafe(16),
        "token_use": token_use,
    }
    if extra:
        payload.update(extra)
    return jwt.encode(
        payload,
        settings.secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    try:
        payload = jwt.decode(
            token,
            settings.secret_key.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
            issuer="mtip",
        )
    except jwt.PyJWTError as exc:
        raise AuthenticationError("invalid or expired token") from exc
    if not isinstance(payload, dict) or "sub" not in payload:
        raise AuthenticationError("invalid token payload")
    if not payload.get("jti"):
        raise AuthenticationError("token session identifier required")
    return payload
