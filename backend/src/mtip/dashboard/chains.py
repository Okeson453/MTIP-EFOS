"""Per-chain analytics from ingested records and adapter health."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.chains.capabilities import capabilities_for
from mtip.chains.registry import CHAIN_ADAPTER_FAMILIES
from mtip.db.models.chains import Chain
from mtip.db.models.execution import ExecutionChainStatus
from mtip.db.models.ingestion import AdapterHealthSnapshot, IngestionCheckpoint
from mtip.db.models.market import LiquidityPool, Token, TokenLaunch, TokenPerformance, TradingPair


async def _count_by_chain(session: AsyncSession, column: Any) -> dict[Any, int]:
    rows = (await session.execute(select(column, func.count()).group_by(column))).all()
    return {chain_id: int(count) for chain_id, count in rows}


async def _latest_metric_by_token(
    session: AsyncSession, column: Any
) -> dict[Any, tuple[Any, Decimal]]:
    latest: dict[Any, tuple[Any, Decimal]] = {}
    rows = (
        await session.execute(
            select(Token.chain_id, TokenPerformance.token_id, column)
            .join(Token, Token.id == TokenPerformance.token_id)
            .where(column.is_not(None))
            .distinct(TokenPerformance.token_id)
            .order_by(TokenPerformance.token_id, TokenPerformance.observed_at.desc())
        )
    ).all()
    for chain_id, token_id, value in rows:
        if value is None:
            continue
        latest[token_id] = (chain_id, Decimal(str(value)))
    return latest


async def collect_chain_analytics(session: AsyncSession) -> dict[str, Any]:
    chains = (await session.scalars(select(Chain).order_by(Chain.slug))).all()
    snapshots = {
        row.chain_slug: row for row in (await session.scalars(select(AdapterHealthSnapshot))).all()
    }
    execution = {
        row.chain_slug: row for row in (await session.scalars(select(ExecutionChainStatus))).all()
    }
    checkpoints: dict[str, IngestionCheckpoint] = {}
    for row in (await session.scalars(select(IngestionCheckpoint))).all():
        current = checkpoints.get(row.chain_slug)
        if current is None or (
            row.heartbeat_at is not None
            and (current.heartbeat_at is None or row.heartbeat_at > current.heartbeat_at)
        ):
            checkpoints[row.chain_slug] = row

    token_counts = await _count_by_chain(session, Token.chain_id)
    pair_counts = await _count_by_chain(session, TradingPair.chain_id)
    pool_counts = await _count_by_chain(session, LiquidityPool.chain_id)
    launch_counts = await _count_by_chain(session, TokenLaunch.chain_id)
    latest_prices = await _latest_metric_by_token(session, TokenPerformance.price_usd)
    latest_volumes = await _latest_metric_by_token(session, TokenPerformance.volume_60m_usd)
    latest_liquidity = await _latest_metric_by_token(session, TokenPerformance.liquidity_usd)

    priced_by_chain: dict[Any, int] = {}
    volume_by_chain: dict[Any, Decimal] = {}
    liquidity_by_chain: dict[Any, Decimal] = {}
    volume_tokens: dict[Any, int] = {}
    liquidity_tokens: dict[Any, int] = {}
    for _token_id, (chain_id, _price) in latest_prices.items():
        priced_by_chain[chain_id] = priced_by_chain.get(chain_id, 0) + 1
    for _token_id, (chain_id, volume) in latest_volumes.items():
        volume_by_chain[chain_id] = volume_by_chain.get(chain_id, Decimal("0")) + volume
        volume_tokens[chain_id] = volume_tokens.get(chain_id, 0) + 1
    for _token_id, (chain_id, liquidity) in latest_liquidity.items():
        liquidity_by_chain[chain_id] = liquidity_by_chain.get(chain_id, Decimal("0")) + liquidity
        liquidity_tokens[chain_id] = liquidity_tokens.get(chain_id, 0) + 1

    rows: list[dict[str, Any]] = []
    adapters_up = 0
    for chain in chains:
        snap = snapshots.get(chain.slug)
        exe = execution.get(chain.slug)
        checkpoint = checkpoints.get(chain.slug)
        adapter_status = snap.status if snap else "unknown"
        if adapter_status == "up":
            adapters_up += 1
        volume_count = volume_tokens.get(chain.id, 0)
        liquidity_count = liquidity_tokens.get(chain.id, 0)
        rows.append(
            {
                "id": str(chain.id),
                "slug": chain.slug,
                "name": chain.name,
                "family": chain.family,
                "native_symbol": chain.native_symbol,
                "is_enabled": chain.is_enabled,
                "is_production_priority": chain.is_production_priority,
                "adapter_family": CHAIN_ADAPTER_FAMILIES.get(chain.slug),
                "adapter_status": adapter_status,
                "latest_ref": snap.latest_ref if snap else None,
                "checked_at": snap.checked_at.isoformat() if snap else None,
                "token_count": token_counts.get(chain.id, 0),
                "pair_count": pair_counts.get(chain.id, 0),
                "pool_count": pool_counts.get(chain.id, 0),
                "launch_count": launch_counts.get(chain.id, 0),
                "priced_token_count": priced_by_chain.get(chain.id, 0),
                "volume_60m_usd": (str(volume_by_chain[chain.id]) if volume_count else None),
                "volume_state": "sampled" if volume_count else "unavailable",
                "liquidity_usd": (str(liquidity_by_chain[chain.id]) if liquidity_count else None),
                "liquidity_state": "sampled" if liquidity_count else "unavailable",
                "execution_supported": bool(exe.execution_supported) if exe else False,
                "capabilities": capabilities_for(chain.slug).as_dict(),
                "quote_ready": bool(exe.quote_ready) if exe else False,
                "rpc_ok": bool(exe.rpc_ok) if exe else adapter_status == "up",
                "execution_reason": (
                    exe.reason
                    if exe
                    else "MLE has not recorded execution readiness for this chain."
                ),
                "checkpoint_cursor": checkpoint.cursor if checkpoint else None,
                "checkpoint_heartbeat_at": (
                    checkpoint.heartbeat_at.isoformat()
                    if checkpoint and checkpoint.heartbeat_at
                    else None
                ),
            }
        )

    return {
        "phase": 14,
        "chains": rows,
        "count": len(rows),
        "adapters_up": adapters_up,
        "production_priority": "solana",
        "note": (
            "Counts and volumes come from ingested records only. Missing prices, "
            "volume, or liquidity stay unavailable and are never invented."
        ),
        "empty_reason": None if rows else "No chains are registered.",
    }
