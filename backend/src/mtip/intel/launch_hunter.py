"""LaunchHunter: age-ranked emerging-token discovery over persisted MTIP records."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.core.time import utcnow
from mtip.db.models.chains import Chain
from mtip.db.models.intel import LaunchHuntCandidate
from mtip.db.models.market import LiquidityPool, Token, TokenLaunch, TokenPerformance, TradingPair


def token_age_seconds(
    *,
    launched_at: datetime | None,
    first_seen_at: datetime | None,
    now: datetime | None = None,
) -> int | None:
    current = now or utcnow()
    stamp = launched_at or first_seen_at
    if stamp is None:
        return None
    return max(int((current - stamp).total_seconds()), 0)


def rank_launch_candidates(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Newest observed launches first. Missing age sorts last."""

    def key(row: dict[str, Any]) -> tuple[int, int, str]:
        age = row.get("token_age_seconds")
        missing = 1 if age is None else 0
        return (missing, int(age or 0), str(row.get("address") or ""))

    ranked = sorted(rows, key=key)
    for index, row in enumerate(ranked, start=1):
        row["hunt_rank"] = index
    return ranked


class LaunchHunter:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def run_cycle(self, *, limit: int = 200) -> dict[str, Any]:
        await self._refresh_launch_rows()
        now = utcnow()
        launches = (
            await self.session.execute(
                select(TokenLaunch, Token, Chain)
                .join(Token, Token.id == TokenLaunch.token_id)
                .join(Chain, Chain.id == TokenLaunch.chain_id)
                .order_by(TokenLaunch.created_at.desc())
                .limit(limit)
            )
        ).all()
        prepared: list[dict[str, Any]] = []
        for launch, token, chain in launches:
            liquidity = await self._latest_liquidity(token.id)
            if liquidity is not None and launch.initial_liquidity_usd is None:
                launch.initial_liquidity_usd = liquidity
            pool = await self._latest_pool(token.id)
            if (
                pool is not None
                and launch.migrated_pool_id is None
                and launch.launchpad
                in {
                    "pump.fun",
                    "bonk.fun",
                    "raydium-launchlab",
                }
            ):
                launch.migrated_pool_id = pool.id
            age = token_age_seconds(
                launched_at=launch.launched_at,
                first_seen_at=token.first_seen_at,
                now=now,
            )
            prepared.append(
                {
                    "token_id": token.id,
                    "chain_id": chain.id,
                    "chain": chain.slug,
                    "address": token.address,
                    "symbol": token.symbol,
                    "launchpad": launch.launchpad,
                    "token_age_seconds": age,
                    "liquidity_usd": liquidity,
                    "launched_at": launch.launched_at.isoformat() if launch.launched_at else None,
                    "migrated_pool_id": str(launch.migrated_pool_id)
                    if launch.migrated_pool_id
                    else None,
                }
            )
        ranked = rank_launch_candidates(prepared)
        written = 0
        for row in ranked:
            existing = await self.session.scalar(
                select(LaunchHuntCandidate).where(LaunchHuntCandidate.token_id == row["token_id"])
            )
            candidate = existing or LaunchHuntCandidate(token_id=row["token_id"])
            candidate.chain_id = row["chain_id"]
            candidate.launchpad = row["launchpad"]
            candidate.token_age_seconds = row["token_age_seconds"]
            candidate.liquidity_usd = row["liquidity_usd"]
            candidate.hunt_rank = int(row["hunt_rank"])
            candidate.status = "observed"
            candidate.evidence = {
                "source": "persisted_launch_and_market_records",
                "launched_at": row["launched_at"],
                "migrated_pool_id": row["migrated_pool_id"],
                "fabricated": False,
            }
            candidate.observed_at = now
            if existing is None:
                self.session.add(candidate)
            written += 1
        await self.session.flush()
        return {"candidates": written, "observed_at": now.isoformat()}

    async def _refresh_launch_rows(self) -> None:
        launches = (await self.session.scalars(select(TokenLaunch))).all()
        for launch in launches:
            token = await self.session.get(Token, launch.token_id)
            if token is None:
                continue
            if launch.launched_at is None and token.first_seen_at is not None:
                launch.launched_at = token.first_seen_at
            pair = await self.session.scalar(
                select(TradingPair)
                .where(TradingPair.base_token_id == token.id)
                .order_by(TradingPair.first_seen_at.asc())
            )
            if launch.launched_at is None and pair is not None and pair.first_seen_at is not None:
                launch.launched_at = pair.first_seen_at

    async def _latest_liquidity(self, token_id: UUID) -> Decimal | None:
        row = await self.session.scalar(
            select(TokenPerformance)
            .where(
                TokenPerformance.token_id == token_id,
                TokenPerformance.liquidity_usd.is_not(None),
            )
            .order_by(TokenPerformance.observed_at.desc())
            .limit(1)
        )
        if row is None or row.liquidity_usd is None:
            return None
        return Decimal(row.liquidity_usd)

    async def _latest_pool(self, token_id: UUID) -> LiquidityPool | None:
        return await self.session.scalar(
            select(LiquidityPool)
            .where((LiquidityPool.token_a_id == token_id) | (LiquidityPool.token_b_id == token_id))
            .order_by(LiquidityPool.created_at.desc())
            .limit(1)
        )
