"""WhaleTracker: large-holder snapshots, accumulation, distribution, conviction."""

from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.core.time import utcnow
from mtip.db.models.intel import TokenHolderSnapshot, WhaleEvent
from mtip.db.models.wallets import TokenHolder, Wallet

WHALE_SHARE = Decimal("0.01")


def classify_holder_delta(
    *,
    previous_share: Decimal | None,
    current_share: Decimal | None,
    previous_balance: Decimal | None,
    current_balance: Decimal | None,
) -> str | None:
    if current_balance is None:
        return None
    if previous_balance is None:
        if current_share is not None and current_share >= WHALE_SHARE:
            return "new_whale"
        return None
    if current_balance > previous_balance:
        return "accumulation"
    if current_balance < previous_balance:
        if current_share is None or current_share < WHALE_SHARE:
            return "distribution_exit"
        return "distribution"
    return None


def conviction_score(
    *,
    share: Decimal | None,
    event_type: str | None,
    observations: int,
) -> Decimal | None:
    if share is None:
        return None
    score = min(share * Decimal("4"), Decimal("1"))
    if event_type == "accumulation":
        score += Decimal("0.15")
    if observations >= 3:
        score += Decimal("0.10")
    if score > 1:
        score = Decimal("1")
    return score.quantize(Decimal("0.0001"))


class WhaleTracker:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def run_cycle(self, *, token_limit: int = 50) -> dict[str, Any]:
        now = utcnow()
        holders = (
            await self.session.scalars(
                select(TokenHolder).order_by(TokenHolder.as_of.desc()).limit(token_limit * 20)
            )
        ).all()
        events = 0
        snapshots = 0
        seen_tokens: set[UUID] = set()
        for holder in holders:
            if holder.is_infrastructure:
                continue
            previous = await self.session.scalar(
                select(TokenHolderSnapshot)
                .where(
                    TokenHolderSnapshot.token_id == holder.token_id,
                    TokenHolderSnapshot.wallet_id == holder.wallet_id,
                )
                .order_by(TokenHolderSnapshot.as_of.desc())
                .limit(1)
            )
            previously_whale = (
                previous is not None
                and previous.share is not None
                and previous.share >= WHALE_SHARE
            )
            if holder.share is not None and holder.share < WHALE_SHARE and not previously_whale:
                continue
            seen_tokens.add(holder.token_id)
            if len(seen_tokens) > token_limit:
                break
            snapshot = TokenHolderSnapshot(
                token_id=holder.token_id,
                wallet_id=holder.wallet_id,
                balance=holder.balance,
                share=holder.share,
                is_infrastructure=holder.is_infrastructure,
                as_of=now,
            )
            self.session.add(snapshot)
            snapshots += 1
            event_type = classify_holder_delta(
                previous_share=previous.share if previous is not None else None,
                current_share=holder.share,
                previous_balance=previous.balance if previous is not None else None,
                current_balance=holder.balance,
            )
            if event_type is None:
                continue
            observations = 1
            if previous is not None:
                observations = 2
            wallet = await self.session.get(Wallet, holder.wallet_id)
            self.session.add(
                WhaleEvent(
                    token_id=holder.token_id,
                    wallet_id=holder.wallet_id,
                    event_type=event_type,
                    share_before=previous.share if previous is not None else None,
                    share_after=holder.share,
                    conviction_score=conviction_score(
                        share=holder.share,
                        event_type=event_type,
                        observations=observations,
                    ),
                    evidence={
                        "wallet_address": wallet.address if wallet is not None else None,
                        "balance_before": str(previous.balance) if previous is not None else None,
                        "balance_after": str(holder.balance),
                        "identity_attribution": False,
                        "fabricated": False,
                    },
                    observed_at=now,
                )
            )
            events += 1
        await self._concentration_events(now)
        await self.session.flush()
        return {"snapshots": snapshots, "events": events, "observed_at": now.isoformat()}

    async def snapshot(self, *, limit: int = 100) -> dict[str, Any]:
        rows = (
            await self.session.scalars(
                select(WhaleEvent).order_by(WhaleEvent.observed_at.desc()).limit(limit)
            )
        ).all()
        payload = []
        for row in rows:
            wallet = await self.session.get(Wallet, row.wallet_id) if row.wallet_id else None
            payload.append(
                {
                    "id": str(row.id),
                    "token_id": str(row.token_id),
                    "wallet_address": wallet.address if wallet is not None else None,
                    "event_type": row.event_type,
                    "share_before": str(row.share_before) if row.share_before is not None else None,
                    "share_after": str(row.share_after) if row.share_after is not None else None,
                    "conviction_score": (
                        str(row.conviction_score) if row.conviction_score is not None else None
                    ),
                    "evidence": row.evidence,
                    "observed_at": row.observed_at.isoformat(),
                }
            )
        return {
            "events": payload,
            "count": len(payload),
            "empty_reason": None
            if payload
            else "No whale accumulation or distribution events have been observed yet.",
            "note": "Whale events use persisted holder snapshots. Missing history stays empty.",
        }

    async def _concentration_events(self, now: Any) -> None:
        snapshots = (
            await self.session.scalars(
                select(TokenHolderSnapshot).order_by(TokenHolderSnapshot.as_of.desc()).limit(400)
            )
        ).all()
        latest_by_token: dict[UUID, list[TokenHolderSnapshot]] = {}
        for row in snapshots:
            latest_by_token.setdefault(row.token_id, [])
            if len(latest_by_token[row.token_id]) < 10:
                latest_by_token[row.token_id].append(row)
        for token_id, rows in latest_by_token.items():
            shares = [Decimal(row.share) for row in rows if row.share is not None]
            if len(shares) < 2:
                continue
            top10 = sum(shares, Decimal("0"))
            self.session.add(
                WhaleEvent(
                    token_id=token_id,
                    wallet_id=None,
                    event_type="concentration_snapshot",
                    share_before=None,
                    share_after=top10,
                    conviction_score=None,
                    evidence={
                        "top_holder_count": len(shares),
                        "identity_attribution": False,
                        "fabricated": False,
                    },
                    observed_at=now,
                )
            )
