"""Authentication endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from mtip.api.deps import Principal, db_session, require_principal, settings_dep
from mtip.config import Settings
from mtip.core.time import utcnow
from mtip.db.models.identity import User, UserRole
from mtip.security.audit import record_audit_event
from mtip.security.passwords import verify_password
from mtip.security.tokens import create_access_token

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=8, max_length=255)


@router.post("/login")
async def login(
    body: LoginRequest,
    session: AsyncSession = Depends(db_session),
    settings: Settings = Depends(settings_dep),
) -> dict[str, Any]:
    user = await session.scalar(
        select(User)
        .options(selectinload(User.roles).selectinload(UserRole.role))
        .where(User.email == body.email)
    )
    if user is None or not user.is_active or not verify_password(body.password, user.password_hash):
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
    user.last_login_at = utcnow()
    await record_audit_event(
        session,
        actor=user.email,
        action="auth.login_succeeded",
        resource_type="user",
        resource_id=str(user.id),
        payload={"roles": roles},
    )
    await session.commit()
    token = create_access_token(settings=settings, subject=user.email, roles=roles)
    return {"access_token": token, "token_type": "bearer", "roles": roles}


@router.get("/me")
async def me(principal: Principal = Depends(require_principal)) -> dict[str, Any]:
    return {"email": principal.user.email, "roles": principal.roles}
