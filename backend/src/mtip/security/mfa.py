"""TOTP MFA enrollment and privileged-action verification."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.cache.redis import RedisClient
from mtip.config import Settings
from mtip.core.time import utcnow
from mtip.db.models.deployment import MfaCredential
from mtip.db.models.identity import User
from mtip.security.audit import record_audit_event
from mtip.security.crypto import decrypt_secret, encrypt_secret
from mtip.security.totp import generate_totp_secret, matching_counter, provisioning_uri


async def load_mfa(session: AsyncSession, user_id: object) -> MfaCredential | None:
    return await session.scalar(select(MfaCredential).where(MfaCredential.user_id == user_id))


async def mfa_status(session: AsyncSession, user: User) -> dict[str, Any]:
    row = await load_mfa(session, user.id)
    enrolled = bool(row is not None and row.enabled and user.mfa_enabled)
    return {
        "enrolled": enrolled,
        "pending_confirmation": bool(row is not None and not row.enabled),
        "confirmed_at": row.confirmed_at.isoformat() if row and row.confirmed_at else None,
        "last_verified_at": (
            row.last_verified_at.isoformat() if row and row.last_verified_at else None
        ),
    }


async def enroll_mfa(
    session: AsyncSession,
    *,
    settings: Settings,
    user: User,
) -> dict[str, Any]:
    existing = await load_mfa(session, user.id)
    if existing is not None and existing.enabled:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="MFA is already enrolled",
        )
    secret = generate_totp_secret()
    encrypted = encrypt_secret(settings, secret)
    if existing is None:
        existing = MfaCredential(
            user_id=user.id,
            secret_encrypted=encrypted,
            enabled=False,
        )
        session.add(existing)
    else:
        existing.secret_encrypted = encrypted
        existing.enabled = False
        existing.confirmed_at = None
    await record_audit_event(
        session,
        actor=user.email,
        action="security.mfa.enroll_started",
        resource_type="mfa_credential",
        resource_id=str(user.id),
        payload={"enrolled": False},
    )
    await session.flush()
    return {
        "secret": secret,
        "otpauth_uri": provisioning_uri(secret=secret, email=user.email),
        "enrolled": False,
        "note": "Store the TOTP secret in an authenticator. It is shown only during enrollment.",
    }


async def confirm_mfa(
    session: AsyncSession,
    *,
    settings: Settings,
    redis: RedisClient,
    user: User,
    code: str,
) -> dict[str, Any]:
    row = await load_mfa(session, user.id)
    if row is None:
        raise HTTPException(status_code=409, detail="MFA enrollment has not started")
    secret = decrypt_secret(settings, row.secret_encrypted)
    counter = matching_counter(secret, code)
    if counter is None:
        raise HTTPException(status_code=401, detail="invalid MFA code")
    await _reject_replay(redis, user_id=str(user.id), credential_id=str(row.id), counter=counter)
    row.enabled = True
    row.confirmed_at = utcnow()
    row.last_verified_at = row.confirmed_at
    user.mfa_enabled = True
    await record_audit_event(
        session,
        actor=user.email,
        action="security.mfa.enrolled",
        resource_type="mfa_credential",
        resource_id=str(user.id),
        payload={"enrolled": True},
    )
    await session.flush()
    return {"enrolled": True, "confirmed_at": row.confirmed_at.isoformat()}


async def verify_mfa_code(
    session: AsyncSession,
    *,
    settings: Settings,
    redis: RedisClient,
    user: User,
    code: str | None,
) -> None:
    row = await load_mfa(session, user.id)
    if row is None or not row.enabled or not user.mfa_enabled:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="MFA enrollment is required before this owner action",
        )
    if not code:
        raise HTTPException(status_code=401, detail="MFA code required")
    secret = decrypt_secret(settings, row.secret_encrypted)
    counter = matching_counter(secret, code)
    if counter is None:
        raise HTTPException(status_code=401, detail="invalid MFA code")
    await _reject_replay(redis, user_id=str(user.id), credential_id=str(row.id), counter=counter)
    row.last_verified_at = utcnow()
    await session.flush()


async def require_mfa_if_enrolled(
    session: AsyncSession,
    *,
    settings: Settings,
    redis: RedisClient,
    user: User,
    code: str | None,
) -> None:
    row = await load_mfa(session, user.id)
    if row is None or not row.enabled or not user.mfa_enabled:
        return
    await verify_mfa_code(session, settings=settings, redis=redis, user=user, code=code)


async def _reject_replay(
    redis: RedisClient, *, user_id: str, credential_id: str, counter: int
) -> None:
    key = f"mfa:{user_id}:{credential_id}:{counter}"
    acquired = await redis.acquire_idempotency(key, ttl_seconds=90)
    if not acquired:
        raise HTTPException(status_code=409, detail="MFA code replay blocked")
