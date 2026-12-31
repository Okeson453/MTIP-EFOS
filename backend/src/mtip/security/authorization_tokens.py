"""Authorization token hashing and at-rest encryption."""

from __future__ import annotations

import hashlib
import hmac

from mtip.config import Settings
from mtip.db.models.risk import RiskAuthorization
from mtip.security.crypto import decrypt_secret, encrypt_secret


def authorization_token_digest(settings: Settings, raw: str) -> str:
    return hmac.new(
        settings.secret_key.get_secret_value().encode("utf-8"),
        raw.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def store_authorization_token(settings: Settings, raw: str) -> tuple[str, str]:
    return authorization_token_digest(settings, raw), encrypt_secret(settings, raw)


def reveal_authorization_token(settings: Settings, row: RiskAuthorization) -> str:
    ciphertext = getattr(row, "token_ciphertext", None)
    if ciphertext:
        return decrypt_secret(settings, ciphertext)
    return row.token


def authorization_token_matches(settings: Settings, row: RiskAuthorization, presented: str) -> bool:
    digest = authorization_token_digest(settings, presented)
    if hmac.compare_digest(row.token, digest):
        return True
    return hmac.compare_digest(row.token, presented)
