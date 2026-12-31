"""Authentication endpoints."""

from __future__ import annotations

from datetime import timedelta
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from mtip.api.deps import Principal, db_session, require_principal, settings_dep
from mtip.cache.redis import get_redis
from mtip.config import Settings
from mtip.core.errors import AuthenticationError
from mtip.core.time import utcnow
from mtip.db.models.identity import ApiKey, User, UserRole
from mtip.security.apikeys import generate_api_key, hash_api_key
from mtip.security.audit import record_audit_event
from mtip.security.mfa import verify_mfa_code
from mtip.security.passwords import verify_password
from mtip.security.sessions import (
    issue_mfa_challenge,
    issue_session,
    revoke_session,
    rotate_refresh,
)
from mtip.security.throttle import clear_failures, is_locked, record_failure
from mtip.security.tokens import decode_access_token

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=8, max_length=255)


class MfaVerifyRequest(BaseModel):
    mfa_token: str = Field(min_length=8, max_length=4096)
    code: str = Field(min_length=6, max_length=8)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=8, max_length=512)


class ApiKeyCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=64)
    scopes: list[str] = Field(default_factory=lambda: ["system:read", "trading:read"])
    expires_in_seconds: int | None = Field(default=None, ge=60, le=60 * 60 * 24 * 365)


async def _user_by_email(session: AsyncSession, email: str) -> User | None:
    return await session.scalar(
        select(User)
        .options(selectinload(User.roles).selectinload(UserRole.role))
        .where(User.email == email)
    )


@router.post("/login")
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(db_session),
    settings: Settings = Depends(settings_dep),
) -> dict[str, Any]:
    redis = get_redis()
    identity = body.email.lower()
    client_ip = request.client.host if request.client else "unknown"
    if await is_locked(redis, kind="login", identity=identity) or await is_locked(
        redis, kind="login-ip", identity=client_ip
    ):
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="login locked")
    user = await _user_by_email(session, body.email)
    if user is None or not user.is_active or not verify_password(body.password, user.password_hash):
        await record_failure(redis, kind="login", identity=identity)
        await record_failure(redis, kind="login-ip", identity=client_ip)
        await record_audit_event(
            session,
            actor=body.email,
            action="auth.login_failed",
            resource_type="user",
            payload={"email": body.email},
        )
        await session.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid credentials")

    roles = [assignment.role.name for assignment in user.roles]
    if user.mfa_enabled:
        challenge = issue_mfa_challenge(settings=settings, subject=user.email, roles=roles)
        await record_audit_event(
            session,
            actor=user.email,
            action="auth.mfa_challenge_issued",
            resource_type="user",
            resource_id=str(user.id),
            payload={"mfa_required": True},
        )
        await session.commit()
        return {
            "mfa_required": True,
            "mfa_token": challenge,
            "token_type": "mfa",
            "roles": roles,
        }

    await clear_failures(redis, kind="login", identity=identity)
    user.last_login_at = utcnow()
    issued = await issue_session(
        session, settings=settings, user=user, roles=roles, mfa_verified=False
    )
    await record_audit_event(
        session,
        actor=user.email,
        action="auth.login_succeeded",
        resource_type="user",
        resource_id=str(user.id),
        payload={"roles": roles},
    )
    await session.commit()
    _set_session_cookie(response, settings, str(issued["access_token"]))
    return {**issued, "roles": roles, "mfa_required": False}


@router.post("/mfa/verify")
async def verify_login_mfa(
    body: MfaVerifyRequest,
    response: Response,
    session: AsyncSession = Depends(db_session),
    settings: Settings = Depends(settings_dep),
) -> dict[str, Any]:
    redis = get_redis()
    try:
        payload = decode_access_token(body.mfa_token, settings)
    except AuthenticationError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=exc.message) from exc
    if payload.get("token_use") != "mfa_challenge":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid MFA challenge"
        )
    email = str(payload["sub"])
    if await is_locked(redis, kind="mfa", identity=email.lower()):
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="MFA locked")
    user = await _user_by_email(session, email)
    if user is None or not user.is_active or not user.mfa_enabled:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid MFA challenge"
        )
    try:
        await verify_mfa_code(session, settings=settings, redis=redis, user=user, code=body.code)
    except HTTPException:
        await record_failure(redis, kind="mfa", identity=email.lower())
        await session.commit()
        raise
    await clear_failures(redis, kind="mfa", identity=email.lower())
    await clear_failures(redis, kind="login", identity=email.lower())
    roles = [assignment.role.name for assignment in user.roles]
    user.last_login_at = utcnow()
    issued = await issue_session(
        session, settings=settings, user=user, roles=roles, mfa_verified=True
    )
    await record_audit_event(
        session,
        actor=user.email,
        action="auth.login_succeeded",
        resource_type="user",
        resource_id=str(user.id),
        payload={"roles": roles, "mfa": True},
    )
    await session.commit()
    _set_session_cookie(response, settings, str(issued["access_token"]))
    return {**issued, "roles": roles, "mfa_required": False}


@router.post("/refresh")
async def refresh(
    body: RefreshRequest,
    response: Response,
    session: AsyncSession = Depends(db_session),
    settings: Settings = Depends(settings_dep),
) -> dict[str, Any]:
    from mtip.db.models.identity import AuthSession
    from mtip.security.sessions import hash_refresh_token

    digest = hash_refresh_token(body.refresh_token)
    row = await session.scalar(select(AuthSession).where(AuthSession.refresh_token_hash == digest))
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid refresh token"
        )
    user = await session.scalar(
        select(User)
        .options(selectinload(User.roles).selectinload(UserRole.role))
        .where(User.id == row.user_id)
    )
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="unknown user")
    roles = [assignment.role.name for assignment in user.roles]
    issued = await rotate_refresh(
        session,
        settings=settings,
        refresh_token=body.refresh_token,
        user=user,
        roles=roles,
    )
    if issued is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="refresh token expired or revoked"
        )
    await session.commit()
    _set_session_cookie(response, settings, str(issued["access_token"]))
    return {**issued, "roles": roles}


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    await revoke_session(session, principal.session_jti)
    await record_audit_event(
        session,
        actor=principal.user.email,
        action="auth.logout",
        resource_type="user",
        resource_id=str(principal.user.id),
        payload={"revoked": True},
    )
    await session.commit()
    response.delete_cookie("mtip_session", path="/")
    del request
    return {"revoked": True}


@router.get("/me")
async def me(principal: Principal = Depends(require_principal)) -> dict[str, Any]:
    return {"email": principal.user.email, "roles": principal.roles}


@router.post("/api-keys")
async def create_api_key(
    body: ApiKeyCreateRequest,
    session: AsyncSession = Depends(db_session),
    settings: Settings = Depends(settings_dep),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    from mtip.security.rbac import Permission, RoleName

    principal.require(Permission.CONFIG_WRITE)
    if RoleName.OWNER.value not in principal.roles:
        raise HTTPException(status_code=403, detail="owner role required")
    raw, prefix = generate_api_key()
    expires_at = None
    if body.expires_in_seconds:
        expires_at = utcnow() + timedelta(seconds=body.expires_in_seconds)
    row = ApiKey(
        user_id=principal.user.id,
        name=body.name,
        key_prefix=prefix,
        key_hash=hash_api_key(settings, raw),
        is_active=True,
        scopes=body.scopes,
        expires_at=expires_at,
    )
    session.add(row)
    await session.commit()
    return {
        "id": str(row.id),
        "name": row.name,
        "key_prefix": row.key_prefix,
        "api_key": raw,
        "scopes": row.scopes,
        "expires_at": row.expires_at.isoformat() if row.expires_at else None,
    }


@router.get("/api-keys")
async def list_api_keys(
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    rows = (await session.scalars(select(ApiKey).where(ApiKey.user_id == principal.user.id))).all()
    return {
        "keys": [
            {
                "id": str(row.id),
                "name": row.name,
                "key_prefix": row.key_prefix,
                "scopes": row.scopes,
                "is_active": row.is_active,
                "expires_at": row.expires_at.isoformat() if row.expires_at else None,
                "revoked_at": row.revoked_at.isoformat() if row.revoked_at else None,
                "last_used_at": row.last_used_at.isoformat() if row.last_used_at else None,
            }
            for row in rows
        ]
    }


@router.post("/api-keys/{key_id}/revoke")
async def revoke_api_key(
    key_id: UUID,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    row = await session.get(ApiKey, key_id)
    if row is None or row.user_id != principal.user.id:
        raise HTTPException(status_code=404, detail="api key not found")
    row.is_active = False
    row.revoked_at = utcnow()
    await session.commit()
    return {"id": str(row.id), "revoked": True}


def _set_session_cookie(response: Response, settings: Settings, token: str) -> None:
    response.set_cookie(
        key="mtip_session",
        value=token,
        httponly=True,
        secure=settings.environment == "production",
        samesite="lax",
        max_age=settings.access_token_ttl_seconds,
        path="/",
    )
