"""Tamper-evident audit writer."""

from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.core.time import utcnow
from mtip.db.models.audit import AuditEvent
from mtip.metrics import AUDIT_EVENTS

GENESIS_HASH = "0" * 64


def canonical_payload(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def compute_event_hash(
    *,
    prev_hash: str,
    occurred_at: str,
    actor: str,
    action: str,
    resource_type: str,
    resource_id: str | None,
    payload_hash: str,
) -> str:
    material = "|".join(
        [
            prev_hash,
            occurred_at,
            actor,
            action,
            resource_type,
            resource_id or "",
            payload_hash,
        ]
    )
    return sha256_hex(material)


async def latest_event_hash(session: AsyncSession) -> str:
    result = await session.execute(
        select(AuditEvent.event_hash).order_by(AuditEvent.occurred_at.desc()).limit(1)
    )
    current = result.scalar_one_or_none()
    return current or GENESIS_HASH


async def record_audit_event(
    session: AsyncSession,
    *,
    actor: str,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    correlation_id: uuid.UUID | None = None,
    payload: dict[str, Any] | None = None,
) -> AuditEvent:
    body = payload or {}
    occurred_at = utcnow()
    payload_hash = sha256_hex(canonical_payload(body))
    prev_hash = await latest_event_hash(session)
    event_hash = compute_event_hash(
        prev_hash=prev_hash,
        occurred_at=occurred_at.isoformat(),
        actor=actor,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        payload_hash=payload_hash,
    )
    event = AuditEvent(
        occurred_at=occurred_at,
        actor=actor,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        correlation_id=correlation_id,
        payload=body,
        payload_hash=payload_hash,
        prev_hash=prev_hash,
        event_hash=event_hash,
    )
    session.add(event)
    await session.flush()
    AUDIT_EVENTS.labels(action=action).inc()
    return event
