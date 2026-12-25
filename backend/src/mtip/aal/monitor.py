"""Aggregate worker heartbeat freshness. Stale workers raise outage alerts."""

from __future__ import annotations

from typing import Any

from mtip.aal.types import WORKER_HEARTBEATS
from mtip.cache.redis import RedisClient
from mtip.config import Settings


async def collect_health(redis: RedisClient, settings: Settings) -> dict[str, Any]:
    workers: list[dict[str, Any]] = []
    stale: list[str] = []
    values = await redis.mget([key for _name, key in WORKER_HEARTBEATS])
    heartbeats = dict(zip((name for name, _key in WORKER_HEARTBEATS), values, strict=True))
    for name, key in WORKER_HEARTBEATS:
        value = heartbeats.get(name)
        required = True
        if name == "signer" and not settings.signer_enabled:
            status = "disabled"
            required = False
        elif value:
            status = "fresh"
        else:
            status = "stale"
            if required:
                stale.append(name)
        workers.append(
            {
                "name": name,
                "heartbeat_key": key,
                "status": status,
                "required": required,
            }
        )
    portfolio_unmanaged = any(
        item["name"] in {"rme", "mle", "mae"} and item["status"] == "stale" for item in workers
    )
    overall = "ok"
    if stale:
        overall = "degraded" if not portfolio_unmanaged else "outage"
    return {
        "status": overall,
        "stale_workers": stale,
        "portfolio_unmanaged_risk": portfolio_unmanaged,
        "workers": workers,
        "note": (
            "A stale RME, MAE, or MLE heartbeat means the portfolio may be unmanaged. "
            "Outages are never treated as healthy."
        ),
    }
