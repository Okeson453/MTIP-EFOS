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
from mtip.core.time import utcnow
from mtip.db.models.identity import ApiKey, User, UserRole
from mtip.db.session import get_session_factory
from mtip.events.bus import EventBus
from mtip.events.runtime import get_event_bus
from mtip.security.apikeys import api_key_matches, api_key_usable, scope_allows
from mtip.security.rbac import Permission, has_permission
from mtip.security.sessions import load_active_session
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
    def __init__(
        self,
        user: User,
        roles: list[str],
        *,
        auth_method: str = "bearer",
        scopes: list[str] | None = None,
        session_jti: str | None = None,
    ) -> None:
        self.user = user
        self.roles = roles
        self.auth_method = auth_method
        self.scopes = scopes or ["*"]
        self.session_jti = session_jti

    def require(self, permission: Permission) -> None:
        if not has_permission(self.roles, permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"missing permission {permission}",
            )
        if self.auth_method == "api_key" and not scope_allows(self.scopes, permission.value):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"api key missing scope {permission.value}",
            )


async def _load_user(session: AsyncSession, email: str) -> User | None:
    return await session.scalar(
        select(User)
        .options(selectinload(User.roles).selectinload(UserRole.role))
        .where(User.email == email)
    )


async def optional_principal(
    request: Request,
    session: Annotated[AsyncSession, Depends(db_session)],
    settings: Annotated[Settings, Depends(settings_dep)],
    authorization: Annotated[str | None, Header()] = None,
    x_api_key: Annotated[str | None, Header()] = None,
) -> Principal | None:
    if x_api_key:
        principal = await _principal_from_api_key(session, settings, x_api_key)
        request.state.principal = principal.user.email
        request.state.auth_session = None
        return principal
    if not authorization or not authorization.lower().startswith("bearer "):
        cookie = request.cookies.get("mtip_session")
        if cookie:
            authorization = f"Bearer {cookie}"
        else:
            return None
    token = authorization.split(" ", 1)[1]
    try:
        payload = decode_access_token(token, settings)
    except AuthenticationError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=exc.message) from exc
    if payload.get("token_use") not in {None, "access"}:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid token use")
    user = await _load_user(session, str(payload["sub"]))
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="unknown user")
    if not payload.get("jti"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="token session identifier required"
        )
    auth_session = await load_active_session(session, payload.get("jti"))
    if auth_session is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="session expired or revoked"
        )
    roles = [assignment.role.name for assignment in user.roles]
    request.state.principal = user.email
    request.state.auth_session = auth_session
    return Principal(user, roles, session_jti=payload.get("jti"))


async def _principal_from_api_key(session: AsyncSession, settings: Settings, raw: str) -> Principal:
    prefix = raw[:12]
    row = await session.scalar(select(ApiKey).where(ApiKey.key_prefix == prefix))
    if row is None or not api_key_matches(settings, raw, row.key_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid api key")
    reason = api_key_usable(row)
    if reason is not None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=reason)
    user = await session.scalar(
        select(User)
        .options(selectinload(User.roles).selectinload(UserRole.role))
        .where(User.id == row.user_id)
    )
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="unknown user")
    row.last_used_at = utcnow()
    await session.flush()
    roles = [assignment.role.name for assignment in user.roles]
    scopes = list(row.scopes or [])
    return Principal(user, roles, auth_method="api_key", scopes=scopes)


async def require_principal(
    principal: Annotated[Principal | None, Depends(optional_principal)],
) -> Principal:
    if principal is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="authentication required"
        )
    return principal


async def authenticate_websocket_token(
    session: AsyncSession,
    settings: Settings,
    token: str | None,
) -> Principal | None:
    if not token:
        return None
    try:
        payload = decode_access_token(token, settings)
    except AuthenticationError:
        return None
    if payload.get("token_use") not in {None, "access"}:
        return None
    user = await _load_user(session, str(payload["sub"]))
    if user is None or not user.is_active:
        return None
    if not payload.get("jti") or await load_active_session(session, payload.get("jti")) is None:
        return None
    roles = [assignment.role.name for assignment in user.roles]
    return Principal(user, roles, session_jti=payload.get("jti"))
