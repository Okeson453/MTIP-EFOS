"""Bound idempotency ledgers so processed-event rows cannot grow without limit."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.core.time import utcnow
from mtip.db.models.infra import ProcessedEvent


async def purge_processed_events(
    session: AsyncSession,
    *,
    retention_days: int,
    batch_size: int = 5000,
) -> int:
    if retention_days < 1:
        raise ValueError("retention_days must be >= 1")
    cutoff = utcnow() - timedelta(days=retention_days)
    stale = (
        await session.scalars(
            select(ProcessedEvent.idempotency_key)
            .where(ProcessedEvent.processed_at < cutoff)
            .limit(batch_size)
        )
    ).all()
    if not stale:
        return 0
    result = await session.execute(
        delete(ProcessedEvent).where(ProcessedEvent.idempotency_key.in_(list(stale)))
    )
    return int(getattr(result, "rowcount", 0) or 0)
