"""Pre-flight live readiness. Missing signer, capital, MFA, or integrity stay blocked."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.aal.types import WORKER_HEARTBEATS
from mtip.cache.redis import RedisClient
from mtip.config import Settings
from mtip.db.models.deployment import MfaCredential
from mtip.db.models.identity import User
from mtip.deployment.store import DeploymentStore
from mtip.deployment.types import DEPLOYMENT_NOTE
from mtip.providers.integrity import IntegrityStore
from mtip.rme.persist import RmeStore
from mtip.security.mfa import mfa_status

SIGNER_READY_KEY = "mtip:signer:ready"
SIGNER_HEARTBEAT_KEY = "mtip:signer:heartbeat"


async def collect_readiness(
    session: AsyncSession,
    *,
    settings: Settings,
    redis: RedisClient,
    owner: User | None = None,
) -> dict[str, Any]:
    rme = RmeStore(session)
    mode, config = await rme.ensure_defaults(settings)
    limits = await rme.load_limits(settings)
    keys = await rme.active_trading_keys()
    store = DeploymentStore(session)
    state = await store.ensure_defaults()
    integrity = await IntegrityStore(redis).load()
    signer_ready = await redis.get(SIGNER_READY_KEY)
    signer_heartbeat = await redis.get(SIGNER_HEARTBEAT_KEY) is not None
    heartbeats = await _heartbeat_status(redis)
    stale = [name for name, ok in heartbeats.items() if not ok]
    chains = await store.enabled_chains()
    enabled_chains = [chain.slug for chain in chains if chain.is_enabled]
    strategies = await store.strategies()
    enabled_strategies = [row.name for row in strategies if row.is_enabled]
    if owner is not None:
        mfa = await mfa_status(session, owner)
    else:
        enrolled = int(
            await session.scalar(
                select(func.count())
                .select_from(MfaCredential)
                .where(MfaCredential.enabled.is_(True))
            )
            or 0
        )
        mfa = {"enrolled": enrolled > 0, "pending_confirmation": False}

    checks: dict[str, dict[str, Any]] = {
        "paper_default": {
            "ok": mode.mode in {"paper", "live", "emergency_suspension"},
            "detail": mode.mode,
        },
        "emergency_clear": {
            "ok": mode.mode != "emergency_suspension",
            "detail": mode.mode,
        },
        "live_trading_enabled": {
            "ok": settings.live_trading_enabled,
            "detail": "enabled" if settings.live_trading_enabled else "disabled",
        },
        "signer_enabled": {
            "ok": settings.signer_enabled,
            "detail": "enabled" if settings.signer_enabled else "disabled",
        },
        "signer_ready": {
            "ok": signer_ready == "ready" and signer_heartbeat,
            "detail": signer_ready or "not_ready",
        },
        "trading_wallet_key": {
            "ok": bool(keys),
            "detail": f"{len(keys)} active trading key(s)" if keys else "unconfigured",
        },
        "live_capital": {
            "ok": limits.live_capital_usd is not None and limits.live_capital_usd > 0,
            "detail": (
                str(limits.live_capital_usd)
                if limits.live_capital_usd is not None
                else "unconfigured"
            ),
        },
        "rme_limits": {
            "ok": limits.max_position_pct > 0 and limits.max_daily_loss_pct > 0,
            "detail": "active",
        },
        "data_integrity": {
            "ok": bool(integrity and integrity.market_data_reliable),
            "detail": (
                "reliable"
                if integrity and integrity.market_data_reliable
                else "unreliable_or_unavailable"
            ),
        },
        "worker_heartbeats": {
            "ok": not stale,
            "detail": "fresh" if not stale else ",".join(stale),
        },
        "supported_chains": {
            "ok": bool(enabled_chains),
            "detail": ",".join(enabled_chains) if enabled_chains else "none_enabled",
        },
        "strategies": {
            "ok": bool(enabled_strategies),
            "detail": f"{len(enabled_strategies)} enabled",
        },
        "mfa": {
            "ok": bool(mfa.get("enrolled")),
            "detail": "enrolled" if mfa.get("enrolled") else "not_enrolled",
        },
        "treasury_separation": {
            "ok": state.treasury_separation_enforced and not state.treasury_signing_allowed,
            "detail": "enforced",
        },
        "withdrawals_restricted": {
            "ok": not state.withdrawals_allowed,
            "detail": "restricted",
        },
    }
    blocked = [name for name, check in checks.items() if not check["ok"]]
    ready = not blocked
    payload = {
        "phase": 15,
        "ready": ready,
        "mode": mode.mode,
        "live_trading_enabled": settings.live_trading_enabled,
        "live_broadcast_allowed": False if mode.mode != "live" else ready,
        "blocked_reasons": blocked,
        "checks": checks,
        "heartbeats": heartbeats,
        "supported_chains": enabled_chains,
        "enabled_strategies": enabled_strategies,
        "live_capital_usd": (
            str(limits.live_capital_usd) if limits.live_capital_usd is not None else None
        ),
        "emergency_policy": config.emergency_policy,
        "mfa": mfa,
        "keys_exposed": False,
        "note": DEPLOYMENT_NOTE,
    }
    state.last_readiness = {
        "ready": ready,
        "blocked_reasons": blocked,
        "mode": mode.mode,
    }
    await session.flush()
    return payload


async def _heartbeat_status(redis: RedisClient) -> dict[str, bool]:
    status: dict[str, bool] = {}
    for name, key in WORKER_HEARTBEATS:
        status[name] = await redis.get(key) is not None
    status["deployment"] = await redis.get("mtip:deployment:heartbeat") is not None
    return status
