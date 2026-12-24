"""Public configuration status. Secrets are never returned."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from mtip.cache.redis import get_redis
from mtip.config import Settings
from mtip.mcie.persist import McieStore
from mtip.rme.persist import RmeStore

SIGNER_READY_KEY = "mtip:signer:ready"
SIGNER_HEARTBEAT_KEY = "mtip:signer:heartbeat"

DASHBOARD_NOTE = (
    "Dashboard figures come from live APIs and persisted ledgers. "
    "Missing prices, scores, rankings, fills, PnL, and PASS verdicts stay "
    "unavailable, unverified, unconfigured, or insufficient_sample. "
    "Live, paper, shadow, simulated, and preview states stay labelled."
)


def _integration(configured: bool, *, public_feed: bool = False) -> dict[str, Any]:
    if configured:
        status = "configured"
    elif public_feed:
        status = "public_feed"
    else:
        status = "unconfigured"
    return {
        "configured": configured,
        "status": status,
        "secret_present": configured,
        "value": None,
    }


async def collect_config_status(session: AsyncSession, settings: Settings) -> dict[str, Any]:
    """Return live operational settings with every secret masked."""
    rme = RmeStore(session)
    mode, _config = await rme.ensure_defaults(settings)
    limits = await rme.load_limits(settings)
    screening = await McieStore(session).load_thresholds(settings)
    await session.commit()

    redis = get_redis()
    signer_ready = await redis.get(SIGNER_READY_KEY)
    keyed = settings.keyed_providers()
    public_feeds = {"rugcheck", "goplus"}
    integrations = {
        name: _integration(enabled, public_feed=name in public_feeds and not enabled)
        for name, enabled in keyed.items()
    }
    integrations["grok"] = _integration(settings.grok_configured)
    integrations["telegram"] = _integration(settings.telegram_configured)
    integrations["signer"] = {
        "configured": settings.signer_enabled,
        "status": signer_ready or ("enabled" if settings.signer_enabled else "unconfigured"),
        "ready": signer_ready == "ready",
        "heartbeat_ok": await redis.get(SIGNER_HEARTBEAT_KEY) is not None,
        "secret_present": settings.signer_enabled,
        "value": None,
        "keys_exposed": False,
    }

    paper_capital = limits.paper_capital_usd
    return {
        "phase": 13,
        "trading_mode": mode.mode,
        "env_trading_mode": settings.trading_mode,
        "live_trading_enabled": settings.live_trading_enabled,
        "live_activated_at": (
            mode.live_activated_at.isoformat() if mode.live_activated_at else None
        ),
        "emergency_policy": mode.emergency_policy,
        "risk": limits.as_dict(),
        "screening": screening.as_dict(),
        "grok": {
            "configured": settings.grok_configured,
            "status": "configured" if settings.grok_configured else "unconfigured",
            "classifier_model": settings.xai_classifier_model,
            "reasoning_model": settings.xai_reasoning_model,
            "api_key": None,
        },
        "signer_enabled": settings.signer_enabled,
        "paper_capital_usd": str(paper_capital) if paper_capital is not None else None,
        "paper_capital_state": "configured" if paper_capital is not None else "unconfigured",
        "telegram": {
            "configured": settings.telegram_configured,
            "status": "configured" if settings.telegram_configured else "unconfigured",
            "bot_token": None,
            "chat_id": None,
        },
        "integrations": integrations,
        "secrets_masked": True,
        "note": (
            "Secrets stay masked. Configuration mutations require RBAC. "
            "Unconfigured integrations never invent receipts, keys, or live fills."
        ),
    }
