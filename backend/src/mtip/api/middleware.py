"""Correlation ID, metrics, and rate-limit middleware."""

from __future__ import annotations

import time
import uuid
from collections.abc import Awaitable, Callable

import structlog
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from mtip.api.auth_policy import is_public_http_path, required_scope_for
from mtip.cache.redis import get_redis
from mtip.config import get_settings
from mtip.core.errors import AuthenticationError
from mtip.db.session import get_session_factory
from mtip.metrics import REQUEST_COUNT, REQUEST_LATENCY
from mtip.security.apikeys import api_key_matches, api_key_usable, scope_allows
from mtip.security.rate_limit import allow_request
from mtip.security.rbac import Permission, has_permission
from mtip.security.sessions import load_active_session
from mtip.security.tokens import decode_access_token

CORRELATION_HEADER = "X-Correlation-ID"


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        correlation_id = request.headers.get(CORRELATION_HEADER) or str(uuid.uuid4())
        request.state.correlation_id = correlation_id
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(correlation_id=correlation_id)
        response = await call_next(request)
        response.headers[CORRELATION_HEADER] = correlation_id
        return response


class MetricsMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        start = time.perf_counter()
        response = await call_next(request)
        path = request.url.path
        REQUEST_LATENCY.labels(method=request.method, path=path).observe(
            time.perf_counter() - start
        )
        REQUEST_COUNT.labels(
            method=request.method, path=path, status=str(response.status_code)
        ).inc()
        return response


class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.url.path in {"/health", "/ready", "/metrics"}:
            return await call_next(request)
        settings = get_settings()
        identity = request.client.host if request.client else "unknown"
        try:
            allowed = await allow_request(
                get_redis(),
                identity=identity,
                limit_per_minute=settings.api_rate_limit_per_minute,
            )
        except Exception:
            allowed = False
        if not allowed:
            return JSONResponse({"detail": "rate limit exceeded"}, status_code=429)
        return await call_next(request)


class AuthenticationMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.method == "OPTIONS":
            return await call_next(request)
        settings = get_settings()
        content_length = request.headers.get("content-length")
        if content_length is not None:
            try:
                if int(content_length) > settings.api_max_body_bytes:
                    return JSONResponse({"detail": "request body too large"}, status_code=413)
            except ValueError:
                return JSONResponse({"detail": "invalid content length"}, status_code=400)
        elif request.method in {"POST", "PUT", "PATCH"}:
            body = await request.body()
            if len(body) > settings.api_max_body_bytes:
                return JSONResponse({"detail": "request body too large"}, status_code=413)
        if is_public_http_path(request.url.path, environment=settings.environment):
            return await call_next(request)
        cookie_only = (
            not request.headers.get("Authorization")
            and not request.headers.get("X-API-Key")
            and request.cookies.get("mtip_session")
        )
        if cookie_only and request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            origin = request.headers.get("origin")
            if origin and origin not in settings.cors_origin_list:
                return JSONResponse({"detail": "origin not allowed"}, status_code=403)
        api_key = request.headers.get("X-API-Key")
        authorization = request.headers.get("Authorization")
        if not authorization:
            cookie = request.cookies.get("mtip_session")
            if cookie:
                authorization = f"Bearer {cookie}"
        try:
            factory = get_session_factory()
            async with factory() as session:
                if api_key:
                    from sqlalchemy import select

                    from mtip.db.models.identity import ApiKey

                    row = await session.scalar(
                        select(ApiKey).where(ApiKey.key_prefix == api_key[:12])
                    )
                    if (
                        row is None
                        or not api_key_matches(settings, api_key, row.key_hash)
                        or api_key_usable(row) is not None
                    ):
                        return JSONResponse({"detail": "authentication required"}, status_code=401)
                    from sqlalchemy.orm import selectinload

                    from mtip.db.models.identity import User, UserRole

                    user = await session.scalar(
                        select(User)
                        .options(selectinload(User.roles).selectinload(UserRole.role))
                        .where(User.id == row.user_id)
                    )
                    if user is None or not user.is_active:
                        return JSONResponse({"detail": "authentication required"}, status_code=401)
                    roles = [assignment.role.name for assignment in user.roles]
                    needed = required_scope_for(request.url.path, request.method)
                    if needed and not scope_allows(list(row.scopes or []), needed):
                        if needed != "system:read" or not scope_allows(
                            list(row.scopes or []), "trading:read"
                        ):
                            return JSONResponse(
                                {"detail": f"api key missing scope {needed}"},
                                status_code=403,
                            )
                    if needed:
                        try:
                            permission = Permission(needed)
                        except ValueError:
                            permission = None
                        if permission is not None and not has_permission(roles, permission):
                            return JSONResponse(
                                {"detail": f"missing permission {needed}"},
                                status_code=403,
                            )
                    from mtip.core.time import utcnow

                    row.last_used_at = utcnow()
                    await session.commit()
                elif authorization and authorization.lower().startswith("bearer "):
                    token = authorization.split(" ", 1)[1]
                    payload = decode_access_token(token, settings)
                    if payload.get("token_use") not in {None, "access"}:
                        return JSONResponse({"detail": "authentication required"}, status_code=401)
                    if not payload.get("jti"):
                        return JSONResponse({"detail": "authentication required"}, status_code=401)
                    if await load_active_session(session, str(payload.get("jti"))) is None:
                        return JSONResponse(
                            {"detail": "session expired or revoked"}, status_code=401
                        )
                    from sqlalchemy import select
                    from sqlalchemy.orm import selectinload

                    from mtip.db.models.identity import User, UserRole

                    user = await session.scalar(
                        select(User)
                        .options(selectinload(User.roles).selectinload(UserRole.role))
                        .where(User.email == str(payload.get("sub")))
                    )
                    if user is None or not user.is_active:
                        return JSONResponse({"detail": "authentication required"}, status_code=401)
                    roles = [assignment.role.name for assignment in user.roles]
                    needed = required_scope_for(request.url.path, request.method)
                    if needed:
                        try:
                            permission = Permission(needed)
                        except ValueError:
                            permission = None
                        if permission is not None and not has_permission(roles, permission):
                            return JSONResponse(
                                {"detail": f"missing permission {needed}"},
                                status_code=403,
                            )
                else:
                    return JSONResponse({"detail": "authentication required"}, status_code=401)
        except AuthenticationError:
            return JSONResponse({"detail": "invalid or expired token"}, status_code=401)
        except Exception:
            return JSONResponse({"detail": "authentication unavailable"}, status_code=503)
        return await call_next(request)
