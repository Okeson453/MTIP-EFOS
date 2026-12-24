"""JWT issuance and verification."""

from __future__ import annotations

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
) -> str:
    now = utcnow()
    payload: dict[str, Any] = {
        "sub": subject,
        "roles": roles,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=settings.access_token_ttl_seconds)).timestamp()),
        "iss": "mtip",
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
    return payload
