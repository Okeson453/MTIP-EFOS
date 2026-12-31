"""Atomic risk reservations linked to proposals."""

from __future__ import annotations

import uuid
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.core.time import utcnow
from mtip.db.models.risk import OperationalModeState, RiskReservation
from mtip.db.models.trading import Order, TradeProposal

RESERVATION_TTL_SECONDS = 300


async def lock_risk_book(session: AsyncSession) -> OperationalModeState | None:
    return await session.scalar(
        select(OperationalModeState)
        .where(OperationalModeState.profile == "default")
        .with_for_update()
    )


async def active_reservations(
    session: AsyncSession, *, mode: str | None = None
) -> list[RiskReservation]:
    stmt = select(RiskReservation).where(RiskReservation.status == "active")
    if mode in {"paper", "live"}:
        stmt = stmt.where(RiskReservation.mode == mode)
    rows = (await session.scalars(stmt)).all()
    return list(rows)


async def reserve_proposal(
    session: AsyncSession,
    *,
    proposal: TradeProposal,
    chain_id: uuid.UUID | None,
    notional_usd: Decimal,
) -> RiskReservation:
    existing = await session.scalar(
        select(RiskReservation).where(RiskReservation.proposal_id == proposal.id).with_for_update()
    )
    if existing is not None and existing.status == "active":
        return existing
    row = existing or RiskReservation(proposal_id=proposal.id, token_id=proposal.token_id)
    row.token_id = proposal.token_id
    row.chain_id = chain_id
    row.mode = proposal.mode if proposal.mode in {"paper", "live"} else "paper"
    row.notional_usd = notional_usd
    row.status = "active"
    row.expires_at = utcnow() + timedelta(seconds=RESERVATION_TTL_SECONDS)
    row.released_at = None
    row.release_reason = None
    if existing is None:
        session.add(row)
    await session.flush()
    return row


async def release_reservation(
    session: AsyncSession,
    *,
    proposal_id: uuid.UUID | None,
    reason: str,
    status: str = "released",
) -> None:
    if proposal_id is None:
        return
    row = await session.scalar(
        select(RiskReservation).where(RiskReservation.proposal_id == proposal_id).with_for_update()
    )
    if row is None or row.status != "active":
        return
    row.status = status
    row.released_at = utcnow()
    row.release_reason = reason[:128]
    await session.flush()


async def reconcile_reservations(session: AsyncSession) -> int:
    now = utcnow()
    rows = (
        await session.scalars(
            select(RiskReservation).where(RiskReservation.status == "active").with_for_update()
        )
    ).all()
    changed = 0
    for row in rows:
        proposal = await session.get(TradeProposal, row.proposal_id)
        in_flight = False
        if proposal is not None and proposal.status == "approved":
            order = await session.scalar(
                select(Order)
                .where(Order.proposal_id == proposal.id)
                .order_by(Order.created_at.desc())
            )
            in_flight = order is None or order.status in {"pending", "submitted", "partial"}
        if in_flight:
            if row.expires_at <= now:
                row.expires_at = now + timedelta(seconds=RESERVATION_TTL_SECONDS)
                changed += 1
            continue
        if row.expires_at <= now:
            row.status = "expired"
            row.released_at = now
            row.release_reason = "reservation_expired"
            changed += 1
            continue
        if proposal is None or proposal.status in {"rejected", "expired"}:
            row.status = "released"
            row.released_at = now
            row.release_reason = "proposal_closed"
            changed += 1
            continue
        if proposal.status == "executed":
            row.status = "converted"
            row.released_at = now
            row.release_reason = "converted_to_position"
            changed += 1
    if changed:
        await session.flush()
    return changed
