"""RFC 6238 TOTP helpers. Secrets stay encrypted at rest."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
from urllib.parse import quote

DIGITS = 6
STEP_SECONDS = 30
WINDOW = 1


def generate_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _normalize_secret(secret: str) -> bytes:
    padded = secret.strip().upper()
    pad = (-len(padded)) % 8
    return base64.b32decode(padded + ("=" * pad), casefold=True)


def totp_code(secret: str, *, for_time: int | None = None, step: int = STEP_SECONDS) -> str:
    counter = int((for_time if for_time is not None else time.time()) // step)
    digest = hmac.new(_normalize_secret(secret), counter.to_bytes(8, "big"), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    truncated = int.from_bytes(digest[offset : offset + 4], "big") & 0x7FFFFFFF
    return str(truncated % (10**DIGITS)).zfill(DIGITS)


def matching_counter(secret: str, code: str, *, for_time: int | None = None) -> int | None:
    cleaned = "".join(ch for ch in code if ch.isdigit())
    if len(cleaned) != DIGITS:
        return None
    now = int(for_time if for_time is not None else time.time())
    current = now // STEP_SECONDS
    for delta in range(-WINDOW, WINDOW + 1):
        counter = current + delta
        if counter < 0:
            continue
        expected = totp_code(secret, for_time=counter * STEP_SECONDS)
        if hmac.compare_digest(expected, cleaned):
            return counter
    return None


def provisioning_uri(*, secret: str, email: str, issuer: str = "MTIP") -> str:
    label = quote(f"{issuer}:{email}")
    return (
        f"otpauth://totp/{label}?secret={secret}&issuer={quote(issuer)}"
        f"&digits={DIGITS}&period={STEP_SECONDS}"
    )
