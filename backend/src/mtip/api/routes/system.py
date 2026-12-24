"""System status and subsystem registry."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip import __version__
from mtip.api.deps import db_session
from mtip.api.routes.health import _check_dependencies
from mtip.config import get_settings
from mtip.core.subsystems import AGENT_HANDOFF, SUBSYSTEMS
from mtip.dashboard.config import collect_config_status
from mtip.db.models.chains import Chain
from mtip.db.models.market import Token, TokenLaunch, TradingPair
from mtip.db.models.risk import OperationalModeState
from mtip.db.models.trading import Order, Position
from mtip.db.models.wallets import TokenHolder, Wallet, WalletCluster, WalletRelationship

router = APIRouter(prefix="/api/v1/system", tags=["system"])


@router.get("/status")
async def system_status(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    settings = get_settings()
    checks = await _check_dependencies()
    chain_count = await session.scalar(select(func.count()).select_from(Chain))
    wallet_count = await session.scalar(select(func.count()).select_from(Wallet))
    holder_count = await session.scalar(select(func.count()).select_from(TokenHolder))
    position_count = await session.scalar(select(func.count()).select_from(Position))
    order_count = await session.scalar(select(func.count()).select_from(Order))
    token_count = await session.scalar(select(func.count()).select_from(Token))
    pair_count = await session.scalar(select(func.count()).select_from(TradingPair))
    launch_count = await session.scalar(select(func.count()).select_from(TokenLaunch))
    cluster_count = await session.scalar(select(func.count()).select_from(WalletCluster))
    relationship_count = await session.scalar(select(func.count()).select_from(WalletRelationship))
    mode_row = await session.scalar(
        select(OperationalModeState).where(OperationalModeState.profile == "default")
    )
    trading_mode = mode_row.mode if mode_row is not None else "paper"
    return {
        "service": settings.app_name,
        "version": __version__,
        "environment": settings.environment,
        "trading_mode": trading_mode,
        "live_trading_enabled": settings.live_trading_enabled,
        "phase": 15,
        "checks": checks,
        "counts": {
            "chains": int(chain_count or 0),
            "wallets": int(wallet_count or 0),
            "token_holders": int(holder_count or 0),
            "positions": int(position_count or 0),
            "orders": int(order_count or 0),
            "tokens": int(token_count or 0),
            "pairs": int(pair_count or 0),
            "launches": int(launch_count or 0),
            "wallet_clusters": int(cluster_count or 0),
            "wallet_relationships": int(relationship_count or 0),
        },
        "agent_handoff": list(AGENT_HANDOFF),
        "notes": [
            "Phase 15 delivers live deployment controls while paper remains the safe default.",
            "Phase 14 validates the end-to-end pipeline and paper trading.",
            "Phase 13 completes dashboard integration across the institutional terminal.",
            "Phase 12 delivers alerts, tamper-evident audit verification, and monitoring.",
            "Phase 11 computes fail-closed live, paper, shadow, and simulated analytics.",
            "Phase 10 routes and simulates multi-chain execution while live broadcast stays gated.",
            "Phase 9 replays persisted history, backtests strategies, and runs paper trading.",
            "Phase 8 enforces deterministic RME checks and isolated transaction signing.",
            "Simulated, paper, and shadow PnL are never presented as live realized profit.",
            "Phase 7 orchestrates Scout, Filter, Analyst, Risk, Executor, and Logger.",
            "Unverified security properties are never treated as safe.",
            "A wallet is never classified as profitable from unrealized gains alone.",
            "Incomplete history is marked incomplete. Missing fills and prices are never invented.",
            "Wallet graph edges never claim real-world identity without reliable public evidence.",
            "Opportunity scores stay blocked when MCIE security or market-data integrity fails.",
            "Strategy ranks stay insufficient-sample until out-of-sample evidence is large enough.",
            "Grok agents never receive private keys and never sign transactions.",
            "When Grok is unavailable, monitoring continues and new proposals stay suspended.",
            "If market-data integrity fails, new trade eligibility is blocked.",
            "Live mode requires explicit owner activation, MFA, RBAC, and a ready isolated signer.",
            "AI agents never receive private keys or unrestricted treasury withdrawals.",
            "Emergency suspension halts new entries and preserves the audit trail.",
        ],
    }


@router.get("/subsystems")
async def subsystems() -> dict[str, Any]:
    return {
        "subsystems": [
            {
                "code": item.code,
                "name": item.name,
                "phase": item.phase,
                "status": item.status,
                "description": item.description,
            }
            for item in SUBSYSTEMS
        ]
    }


@router.get("/config")
async def public_config(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    return await collect_config_status(session, get_settings())
