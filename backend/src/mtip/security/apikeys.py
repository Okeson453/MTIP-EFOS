"""API-key hashing, verification, and lifecycle helpers."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime

from mtip.config import Settings
from mtip.core.time import utcnow
from mtip.db.models.identity import ApiKey

API_KEY_PREFIX_LEN = 12


def generate_api_key() -> tuple[str, str]:
    raw = f"mtip_{secrets.token_urlsafe(32)}"
    return raw, raw[:API_KEY_PREFIX_LEN]


def hash_api_key(settings: Settings, raw: str) -> str:
    return hmac.new(
        settings.secret_key.get_secret_value().encode("utf-8"),
        raw.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def api_key_matches(settings: Settings, raw: str, stored_hash: str) -> bool:
    expected = hash_api_key(settings, raw)
    return hmac.compare_digest(expected, stored_hash)


def api_key_usable(row: ApiKey, *, now: datetime | None = None) -> str | None:
    current = now or utcnow()
    if not row.is_active or row.revoked_at is not None:
        return "api_key_revoked"
    if row.expires_at is not None and row.expires_at <= current:
        return "api_key_expired"
    return None


def scope_allows(scopes: list[str] | None, required: str) -> bool:
    granted = set(scopes or [])
    return "*" in granted or required in granted
