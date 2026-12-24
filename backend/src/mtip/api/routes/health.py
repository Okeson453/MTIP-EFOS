"""Liveness, readiness, and metrics endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Response, status

from mtip import __version__
from mtip.cache.redis import get_redis
from mtip.config import get_settings
from mtip.db.session import ping_database
from mtip.events.runtime import get_event_bus
from mtip.metrics import DEPENDENCY_UP, metrics_payload

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict[str, str]:
    settings = get_settings()
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": __version__,
        "environment": settings.environment,
    }


async def _check_dependencies() -> dict[str, Any]:
    checks: dict[str, Any] = {}

    try:
        await ping_database()
        checks["database"] = {"status": "up"}
        DEPENDENCY_UP.labels(dependency="database").set(1)
    except Exception as exc:  # noqa: BLE001
        checks["database"] = {"status": "down", "detail": str(exc)}
        DEPENDENCY_UP.labels(dependency="database").set(0)

    try:
        redis_ok = await get_redis().ping()
        checks["redis"] = {"status": "up" if redis_ok else "down"}
        DEPENDENCY_UP.labels(dependency="redis").set(1 if redis_ok else 0)
    except Exception as exc:  # noqa: BLE001
        checks["redis"] = {"status": "down", "detail": str(exc)}
        DEPENDENCY_UP.labels(dependency="redis").set(0)

    try:
        kafka_ok = await get_event_bus().ping()
        checks["kafka"] = {"status": "up" if kafka_ok else "down"}
        DEPENDENCY_UP.labels(dependency="kafka").set(1 if kafka_ok else 0)
    except Exception as exc:  # noqa: BLE001
        checks["kafka"] = {"status": "down", "detail": str(exc)}
        DEPENDENCY_UP.labels(dependency="kafka").set(0)

    settings = get_settings()
    checks["grok"] = {
        "status": "configured" if settings.grok_configured else "not_configured",
        "required_for_readiness": False,
    }
    signer_ready = None
    try:
        signer_ready = await get_redis().get("mtip:signer:ready")
    except Exception:  # noqa: BLE001
        signer_ready = None
    if not settings.signer_enabled:
        signer_status = "disabled"
    elif signer_ready == "ready":
        signer_status = "ready"
    else:
        signer_status = "not_ready"
    checks["signer"] = {
        "status": signer_status,
        "required_for_readiness": False,
    }
    return checks


@router.get("/ready")
async def ready(response: Response) -> dict[str, Any]:
    checks = await _check_dependencies()
    required_down = [
        name for name in ("database", "redis", "kafka") if checks[name]["status"] != "up"
    ]
    ready_status = "ready" if not required_down else "not_ready"
    if required_down:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"status": ready_status, "checks": checks}


@router.get("/metrics")
async def metrics() -> Response:
    payload, content_type = metrics_payload()
    return Response(content=payload, media_type=content_type)
