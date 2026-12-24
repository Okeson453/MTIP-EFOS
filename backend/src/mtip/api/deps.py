"""FastAPI dependencies."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from mtip.cache.redis import RedisClient, get_redis
from mtip.config import Settings, get_settings
from mtip.core.errors import AuthenticationError
from mtip.db.models.identity import User, UserRole
from mtip.db.session import get_session_factory
from mtip.events.bus import EventBus
from mtip.events.runtime import get_event_bus
from mtip.security.rbac import Permission, has_permission
from mtip.security.tokens import decode_access_token


async def db_session() -> AsyncIterator[AsyncSession]:
    factory = get_session_factory()
    async with factory() as session:
        yield session


def settings_dep() -> Settings:
    return get_settings()


def redis_dep() -> RedisClient:
    return get_redis()


def event_bus_dep() -> EventBus:
    return get_event_bus()


class Principal:
    def __init__(self, user: User, roles: list[str]) -> None:
        self.user = user
        self.roles = roles

    def require(self, permission: Permission) -> None:
        if not has_permission(self.roles, permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"missing permission {permission}",
            )


async def optional_principal(
    request: Request,
    session: Annotated[AsyncSession, Depends(db_session)],
    settings: Annotated[Settings, Depends(settings_dep)],
    authorization: Annotated[str | None, Header()] = None,
) -> Principal | None:
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    token = authorization.split(" ", 1)[1]
    try:
        payload = decode_access_token(token, settings)
    except AuthenticationError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=exc.message) from exc
    user = await session.scalar(
        select(User)
        .options(selectinload(User.roles).selectinload(UserRole.role))
        .where(User.email == payload["sub"])
    )
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="unknown user")
    roles = [assignment.role.name for assignment in user.roles]
    request.state.principal = user.email
    return Principal(user, roles)


async def require_principal(
    principal: Annotated[Principal | None, Depends(optional_principal)],
) -> Principal:
    if principal is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="authentication required"
        )
    return principal
