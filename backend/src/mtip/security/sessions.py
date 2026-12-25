"""Revocable access and refresh sessions."""

from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.config import Settings
from mtip.core.time import utcnow
from mtip.db.models.identity import AuthSession, User
from mtip.security.tokens import create_access_token

REFRESH_TTL_SECONDS = 60 * 60 * 24 * 7
MFA_CHALLENGE_TTL_SECONDS = 300
STEP_UP_MAX_AGE_SECONDS = 300


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


async def issue_session(
    session: AsyncSession,
    *,
    settings: Settings,
    user: User,
    roles: list[str],
    mfa_verified: bool,
) -> dict[str, str]:
    now = utcnow()
    jti = secrets.token_urlsafe(16)
    refresh = secrets.token_urlsafe(32)
    row = AuthSession(
        user_id=user.id,
        jti=jti,
        refresh_token_hash=hash_refresh_token(refresh),
        expires_at=now + timedelta(seconds=settings.access_token_ttl_seconds),
        refresh_expires_at=now + timedelta(seconds=REFRESH_TTL_SECONDS),
        authenticated_at=now,
        mfa_verified_at=now if mfa_verified else None,
        step_up_at=now if mfa_verified else None,
    )
    session.add(row)
    await session.flush()
    access = create_access_token(
        settings=settings,
        subject=user.email,
        roles=roles,
        jti=jti,
        token_use="access",  # noqa: S106
    )
    return {
        "access_token": access,
        "refresh_token": refresh,
        "token_type": "bearer",
        "jti": jti,
    }


async def load_active_session(session: AsyncSession, jti: str | None) -> AuthSession | None:
    if not jti:
        return None
    row = await session.scalar(select(AuthSession).where(AuthSession.jti == jti))
    if row is None or row.revoked_at is not None:
        return None
    if row.expires_at <= utcnow():
        return None
    return row


async def revoke_session(session: AsyncSession, jti: str | None) -> None:
    if not jti:
        return
    row = await session.scalar(select(AuthSession).where(AuthSession.jti == jti))
    if row is not None and row.revoked_at is None:
        row.revoked_at = utcnow()
        await session.flush()


async def rotate_refresh(
    session: AsyncSession,
    *,
    settings: Settings,
    refresh_token: str,
    user: User,
    roles: list[str],
) -> dict[str, str] | None:
    digest = hash_refresh_token(refresh_token)
    row = await session.scalar(select(AuthSession).where(AuthSession.refresh_token_hash == digest))
    if row is None or row.revoked_at is not None:
        return None
    if row.refresh_expires_at is None or row.refresh_expires_at <= utcnow():
        return None
    if row.user_id != user.id:
        return None
    row.revoked_at = utcnow()
    await session.flush()
    return await issue_session(
        session,
        settings=settings,
        user=user,
        roles=roles,
        mfa_verified=row.mfa_verified_at is not None,
    )


def issue_mfa_challenge(*, settings: Settings, subject: str, roles: list[str]) -> str:
    return create_access_token(
        settings=settings,
        subject=subject,
        roles=roles,
        ttl_seconds=MFA_CHALLENGE_TTL_SECONDS,
        token_use="mfa_challenge",  # noqa: S106
    )
