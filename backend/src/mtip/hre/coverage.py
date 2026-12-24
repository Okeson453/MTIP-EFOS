"""Measure persisted historical coverage. Missing history is never invented."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.db.models.market import TokenLaunch, TokenPerformance
from mtip.db.models.wallets import HistoricalBalance, Transaction, Wallet
from mtip.hre.types import COVERAGE_NOTE, MIN_REPLAY_EVENTS
from mtip.mse.types import MIN_BARS


async def measure_coverage(session: AsyncSession) -> dict[str, Any]:
    perf_rows = int(await session.scalar(select(func.count()).select_from(TokenPerformance)) or 0)
    priced_rows = int(
        await session.scalar(
            select(func.count())
            .select_from(TokenPerformance)
            .where(TokenPerformance.price_usd.is_not(None))
        )
        or 0
    )
    priced_tokens = int(
        await session.scalar(
            select(func.count(func.distinct(TokenPerformance.token_id))).where(
                TokenPerformance.price_usd.is_not(None)
            )
        )
        or 0
    )
    first_obs = await session.scalar(select(func.min(TokenPerformance.observed_at)))
    last_obs = await session.scalar(select(func.max(TokenPerformance.observed_at)))
    tx_count = int(await session.scalar(select(func.count()).select_from(Transaction)) or 0)
    launch_count = int(await session.scalar(select(func.count()).select_from(TokenLaunch)) or 0)
    wallet_count = int(await session.scalar(select(func.count()).select_from(Wallet)) or 0)
    balance_count = int(
        await session.scalar(select(func.count()).select_from(HistoricalBalance)) or 0
    )
    token_bar_rows = (
        await session.execute(
            select(TokenPerformance.token_id, func.count())
            .where(TokenPerformance.price_usd.is_not(None))
            .group_by(TokenPerformance.token_id)
        )
    ).all()
    tokens_with_min_bars = sum(1 for _token_id, bars in token_bar_rows if int(bars) >= MIN_BARS)
    sufficient = priced_rows >= MIN_REPLAY_EVENTS and tokens_with_min_bars > 0
    reasons: list[str] = []
    if priced_rows < MIN_REPLAY_EVENTS:
        reasons.append("insufficient persisted priced observations")
    if tokens_with_min_bars == 0:
        reasons.append("no token has enough verified price bars for replay")
    if first_obs is None or last_obs is None:
        reasons.append("observation window is unavailable")
    return {
        "performance_rows": perf_rows,
        "priced_rows": priced_rows,
        "priced_tokens": priced_tokens,
        "tokens_with_min_bars": tokens_with_min_bars,
        "transactions": tx_count,
        "launches": launch_count,
        "wallets": wallet_count,
        "historical_balances": balance_count,
        "first_observed_at": first_obs.isoformat() if first_obs is not None else None,
        "last_observed_at": last_obs.isoformat() if last_obs is not None else None,
        "sufficient": sufficient,
        "reasons": reasons,
        "note": COVERAGE_NOTE,
        "synthetic_candles": False,
    }
