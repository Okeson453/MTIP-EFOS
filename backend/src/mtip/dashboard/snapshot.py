"""Compact live dashboard snapshot for the terminal shell and overview."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.aal.monitor import collect_health
from mtip.aal.persist import AalStore
from mtip.api.routes.mae import agent_status_payload
from mtip.cache.redis import get_redis
from mtip.config import get_settings
from mtip.dashboard.config import DASHBOARD_NOTE
from mtip.db.models.analytics import TaeRollup
from mtip.db.models.market import Token, TokenLaunch, TradingPair
from mtip.db.models.mcie import TokenIntelligenceReport
from mtip.db.models.mse import MarketRegimeSnapshot
from mtip.db.models.risk import OperationalModeState
from mtip.db.models.trading import Order, Position
from mtip.db.models.wallets import Wallet, WalletPerformance
from mtip.providers.integrity import IntegrityStore, evaluate_integrity


def _metric_from_rollup(payload: dict[str, Any] | None, *path: str) -> dict[str, Any]:
    current: Any = payload or {}
    for key in path:
        if not isinstance(current, dict):
            return {"value": None, "available": False, "state": "unavailable"}
        current = current.get(key)
    if isinstance(current, dict):
        return {
            "value": current.get("value"),
            "available": bool(current.get("available")),
            "state": str(current.get("state") or "unavailable"),
        }
    return {"value": None, "available": False, "state": "unavailable"}


async def collect_dashboard_snapshot(session: AsyncSession) -> dict[str, Any]:
    settings = get_settings()
    redis = get_redis()
    integrity_store = IntegrityStore(redis)
    heartbeat_ok = await integrity_store.heartbeat_fresh()
    integrity = await integrity_store.load()
    if integrity is None:
        integrity = evaluate_integrity(
            solana_rpc_ok=False,
            market_feed_ok=False,
            worker_heartbeat_ok=heartbeat_ok,
            extra_reasons=["No ingestion cycle has published integrity state yet."],
        )
    elif not heartbeat_ok:
        integrity = evaluate_integrity(
            solana_rpc_ok=integrity.feeds.get("solana_rpc") == "up",
            market_feed_ok=integrity.feeds.get("market_feed") == "up",
            worker_heartbeat_ok=False,
        )

    mae = await agent_status_payload(session)
    health = await collect_health(redis, settings)
    alerts = await AalStore(session).alert_counts()
    mode_row = await session.scalar(
        select(OperationalModeState).where(OperationalModeState.profile == "default")
    )
    rollups = {
        row.book: row
        for row in (
            await session.scalars(select(TaeRollup).where(TaeRollup.book.in_(("live", "paper"))))
        ).all()
    }
    live_rollup = rollups.get("live")
    paper_rollup = rollups.get("paper")
    latest_regime = await session.scalar(
        select(MarketRegimeSnapshot).order_by(MarketRegimeSnapshot.observed_at.desc()).limit(1)
    )
    counts = (
        await session.execute(
            select(
                select(func.count())
                .select_from(TokenIntelligenceReport)
                .where(TokenIntelligenceReport.opportunity_status == "scored")
                .scalar_subquery()
                .label("scored"),
                select(func.count())
                .select_from(TokenIntelligenceReport)
                .where(TokenIntelligenceReport.opportunity_status == "blocked")
                .scalar_subquery()
                .label("blocked"),
                select(func.count())
                .select_from(WalletPerformance)
                .where(
                    WalletPerformance.window == "90d",
                    WalletPerformance.profitable.is_(True),
                    WalletPerformance.includes_unrealized_only.is_(False),
                    WalletPerformance.data_complete.is_(True),
                )
                .scalar_subquery()
                .label("profitable"),
                select(func.count())
                .select_from(Position)
                .where(Position.mode == "live", Position.status == "open")
                .scalar_subquery()
                .label("live_positions"),
                select(func.count())
                .select_from(Position)
                .where(Position.mode == "paper", Position.status == "open")
                .scalar_subquery()
                .label("paper_positions"),
                select(func.count())
                .select_from(Order)
                .where(Order.mode == "live")
                .scalar_subquery()
                .label("live_orders"),
                select(func.count()).select_from(Token).scalar_subquery().label("tokens"),
                select(func.count()).select_from(TradingPair).scalar_subquery().label("pairs"),
                select(func.count()).select_from(TokenLaunch).scalar_subquery().label("launches"),
                select(func.count()).select_from(Wallet).scalar_subquery().label("wallets"),
            )
        )
    ).one()
    scored = counts.scored
    blocked = counts.blocked
    profitable = counts.profitable
    live_positions = counts.live_positions
    paper_positions = counts.paper_positions
    live_orders = counts.live_orders
    token_count = counts.tokens
    pair_count = counts.pairs
    launch_count = counts.launches
    wallet_count = counts.wallets

    live_payload = live_rollup.payload if live_rollup is not None else None
    paper_payload = paper_rollup.payload if paper_rollup is not None else None
    live_value = _metric_from_rollup(live_payload, "total_portfolio_value")
    live_pnl = _metric_from_rollup(live_payload, "pnl", "realized")
    paper_value = _metric_from_rollup(paper_payload, "total_portfolio_value")

    return {
        "phase": 15,
        "trading_mode": mode_row.mode if mode_row is not None else "paper",
        "market": {
            "reliable": integrity.market_data_reliable,
            "new_trades_eligible": integrity.new_trades_eligible,
            "heartbeat_ok": heartbeat_ok,
            "tokens": int(token_count or 0),
            "pairs": int(pair_count or 0),
            "launches": int(launch_count or 0),
            "feeds": integrity.feeds,
            "reasons": integrity.reasons,
        },
        "agents": {
            "runtime_status": mae["runtime_status"],
            "heartbeat_ok": mae["heartbeat_ok"],
            "grok_configured": mae["grok_configured"],
            "decisions": mae["counts"].get("decisions", 0),
            "proposals": mae["counts"].get("proposals", 0),
        },
        "scores": {
            "opportunity_scored": int(scored or 0),
            "opportunity_blocked": int(blocked or 0),
            "regime": latest_regime.regime if latest_regime is not None else "unknown",
            "profitable_realized_wallets": int(profitable or 0),
            "wallets": int(wallet_count or 0),
        },
        "portfolio": {
            "live_value": live_value,
            "live_pnl": live_pnl,
            "paper_value": paper_value,
            "live_positions": int(live_positions or 0),
            "paper_positions": int(paper_positions or 0),
            "live_orders": int(live_orders or 0),
            "live_label": "live",
            "paper_label": "paper",
        },
        "alerts": {
            "open": alerts["open"],
            "critical": alerts["critical"],
            "unacknowledged": alerts["unacknowledged"],
        },
        "health": {
            "status": health["status"],
            "stale_workers": health["stale_workers"],
            "portfolio_unmanaged_risk": health["portfolio_unmanaged_risk"],
        },
        "note": DASHBOARD_NOTE,
    }
