"""Correlation ID, metrics, and rate-limit middleware."""

from __future__ import annotations

import time
import uuid
from collections.abc import Awaitable, Callable

import structlog
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from mtip.cache.redis import get_redis
from mtip.config import get_settings
from mtip.metrics import REQUEST_COUNT, REQUEST_LATENCY
from mtip.security.rate_limit import allow_request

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
