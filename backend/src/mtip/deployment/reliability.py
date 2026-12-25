"""DLQ inspection, replay, RPC failover status, and ledger reconciliation."""

from __future__ import annotations

import uuid
from typing import Any

import meteorjson
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.cache.redis import RedisClient
from mtip.config import Settings
from mtip.core.time import utcnow
from mtip.db.models.infra import OutboxEvent
from mtip.deployment.store import DeploymentStore
from mtip.deployment.types import DLQ_REDIS_KEY
from mtip.events.bus import EventBus
from mtip.events.envelope import EventEnvelope
from mtip.mle.reconcile import reconcile_ledger


def rpc_failover_status(settings: Settings) -> dict[str, Any]:
    chains = {
        "solana": settings.solana_rpc_endpoints(),
        "ethereum": settings.evm_rpc_endpoints("ethereum"),
        "bnb": settings.evm_rpc_endpoints("bnb"),
        "base": settings.evm_rpc_endpoints("base"),
        "arbitrum": settings.evm_rpc_endpoints("arbitrum"),
        "polygon": settings.evm_rpc_endpoints("polygon"),
        "avalanche": settings.evm_rpc_endpoints("avalanche"),
        "optimism": settings.evm_rpc_endpoints("optimism"),
    }
    return {
        "failover_configured": all(len(urls) >= 1 for urls in chains.values()),
        "chains": {
            slug: {
                "endpoints": len(urls),
                "primary_configured": bool(urls),
                "failover": len(urls) > 1,
            }
            for slug, urls in chains.items()
        },
        "note": "RPC URLs stay masked. Failover tries the next configured endpoint.",
    }


async def persist_redis_dlq(session: AsyncSession, redis: RedisClient) -> int:
    store = DeploymentStore(session)
    raw_items = await redis.raw.lrange(DLQ_REDIS_KEY, 0, 199)
    persisted = 0
    for raw in raw_items:
        try:
            payload = meteorjson.loads(raw)
        except meteorjson.JSONDecodeError:
            continue
        if not isinstance(payload, dict):
            continue
        key = str(payload.get("idempotency_key") or "")
        if not key:
            continue
        correlation = payload.get("correlation_id")
        correlation_id = None
        if isinstance(correlation, str):
            try:
                correlation_id = uuid.UUID(correlation)
            except ValueError:
                correlation_id = None
        await store.upsert_dlq(
            event_type=str(payload.get("event_type") or "unknown"),
            idempotency_key=key,
            correlation_id=correlation_id,
            payload=payload,
            reason=str(payload.get("dlq_reason") or "dead_letter"),
        )
        persisted += 1
    await session.flush()
    return persisted


async def inspect_dlq(session: AsyncSession, redis: RedisClient) -> dict[str, Any]:
    await persist_redis_dlq(session, redis)
    store = DeploymentStore(session)
    rows = await store.pending_dlq()
    failed_outbox = (
        await session.scalars(
            select(OutboxEvent)
            .where(OutboxEvent.status == "failed")
            .order_by(OutboxEvent.created_at.desc())
            .limit(50)
        )
    ).all()
    return {
        "pending": [
            {
                "id": str(row.id),
                "event_type": row.event_type,
                "idempotency_key": row.idempotency_key,
                "reason": row.reason,
                "status": row.status,
            }
            for row in rows
        ],
        "failed_outbox": [
            {
                "id": str(row.id),
                "event_type": row.event_type,
                "idempotency_key": row.idempotency_key,
                "attempts": row.attempts,
                "last_error": row.last_error,
            }
            for row in failed_outbox
        ],
        "empty_reason": None if rows or failed_outbox else "No dead-letter events are pending.",
    }


async def replay_dlq(
    session: AsyncSession,
    *,
    bus: EventBus,
    record_id: uuid.UUID,
) -> dict[str, Any]:
    store = DeploymentStore(session)
    row = await store.dlq_by_id(record_id)
    if row is None:
        raise ValueError("dead-letter record not found")
    if row.status != "pending":
        raise ValueError("dead-letter record is not pending")
    payload = dict(row.payload)
    payload.pop("dlq_reason", None)
    envelope = EventEnvelope.model_validate(payload)
    await bus.publish(envelope)
    row.status = "replayed"
    row.replayed_at = utcnow()
    await session.flush()
    return {"id": str(row.id), "status": row.status, "event_type": row.event_type}


async def run_reconciliation(session: AsyncSession) -> dict[str, Any]:
    payload = await reconcile_ledger(session)
    store = DeploymentStore(session)
    row = await store.record_reconciliation(payload)
    return {
        **payload,
        "run_id": str(row.id),
        "ran_at": row.ran_at.isoformat(),
    }
