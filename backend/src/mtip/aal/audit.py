"""Tamper-evident audit chain verification."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.db.models.audit import AuditEvent
from mtip.security.audit import GENESIS_HASH, canonical_payload, compute_event_hash, sha256_hex

_BATCH = 500


async def verify_audit_chain(session: AsyncSession) -> dict[str, Any]:
    event_count = int(await session.scalar(select(func.count()).select_from(AuditEvent)) or 0)
    current = GENESIS_HASH
    checked = 0
    seen_hashes: set[str] = set()
    offset = 0
    while True:
        rows = (
            await session.scalars(
                select(AuditEvent)
                .order_by(AuditEvent.occurred_at.asc(), AuditEvent.id.asc())
                .offset(offset)
                .limit(_BATCH)
            )
        ).all()
        if not rows:
            break
        for event in rows:
            if event.prev_hash != current:
                return _broken(checked, event_count, current, "prev_hash_mismatch", event)
            payload_hash = sha256_hex(canonical_payload(event.payload or {}))
            if payload_hash != event.payload_hash:
                return _broken(checked, event_count, current, "payload_hash_mismatch", event)
            expected = compute_event_hash(
                prev_hash=event.prev_hash,
                occurred_at=event.occurred_at.isoformat(),
                actor=event.actor,
                action=event.action,
                resource_type=event.resource_type,
                resource_id=event.resource_id,
                payload_hash=event.payload_hash,
            )
            if event.event_hash != expected:
                return _broken(checked, event_count, current, "event_hash_mismatch", event)
            if event.event_hash in seen_hashes:
                return _broken(checked, event_count, current, "forked_prev_hash", event)
            seen_hashes.add(event.event_hash)
            current = event.event_hash
            checked += 1
        offset += len(rows)
        if len(rows) < _BATCH:
            break

    if checked != event_count:
        return {
            "ok": False,
            "checked": checked,
            "event_count": event_count,
            "head_hash": current,
            "break_reason": "sequence_break",
            "break_event_id": None,
        }
    return {
        "ok": True,
        "checked": checked,
        "event_count": event_count,
        "head_hash": current,
        "break_reason": None,
        "break_event_id": None,
    }


def _broken(
    checked: int,
    event_count: int,
    head_hash: str,
    reason: str,
    event: AuditEvent,
) -> dict[str, Any]:
    return {
        "ok": False,
        "checked": checked,
        "event_count": event_count,
        "head_hash": head_hash,
        "break_reason": reason,
        "break_event_id": str(event.id),
    }
