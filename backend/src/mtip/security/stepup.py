"""Step-up authentication for privileged owner actions."""

from __future__ import annotations

from datetime import timedelta

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.cache.redis import RedisClient
from mtip.config import Settings
from mtip.core.time import utcnow
from mtip.db.models.identity import AuthSession, User
from mtip.security.mfa import load_mfa, verify_mfa_code
from mtip.security.passwords import verify_password
from mtip.security.sessions import STEP_UP_MAX_AGE_SECONDS


async def require_step_up(
    session: AsyncSession,
    *,
    settings: Settings,
    redis: RedisClient,
    user: User,
    auth_session: AuthSession | None,
    mfa_code: str | None = None,
    password: str | None = None,
    session_jti: str | None = None,
) -> None:
    if auth_session is None and session_jti:
        auth_session = await session.scalar(
            select(AuthSession).where(AuthSession.jti == session_jti)
        )
    row = await load_mfa(session, user.id)
    enrolled = bool(row is not None and row.enabled and user.mfa_enabled)
    if enrolled:
        if mfa_code:
            await verify_mfa_code(session, settings=settings, redis=redis, user=user, code=mfa_code)
            if auth_session is not None:
                auth_session.step_up_at = utcnow()
                auth_session.mfa_verified_at = auth_session.step_up_at
            return
        if _recent(auth_session.step_up_at if auth_session is not None else None):
            return
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="step-up MFA required",
        )
    if password and verify_password(password, user.password_hash):
        if auth_session is not None:
            auth_session.step_up_at = utcnow()
        return
    if _recent(auth_session.authenticated_at if auth_session is not None else None):
        return
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="recent re-authentication required",
    )


def _recent(moment: object) -> bool:
    if moment is None:
        return False
    return moment >= utcnow() - timedelta(seconds=STEP_UP_MAX_AGE_SECONDS)  # type: ignore[operator]
