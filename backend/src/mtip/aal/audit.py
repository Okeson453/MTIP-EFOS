"""Tamper-evident audit chain verification."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.db.models.audit import AuditEvent
from mtip.security.audit import GENESIS_HASH, canonical_payload, compute_event_hash, sha256_hex


async def verify_audit_chain(session: AsyncSession) -> dict[str, Any]:
    rows = (await session.scalars(select(AuditEvent))).all()
    by_prev: dict[str, list[AuditEvent]] = defaultdict(list)
    for event in rows:
        by_prev[event.prev_hash].append(event)

    current = GENESIS_HASH
    checked = 0
    visited: set[tuple[str, str]] = set()
    while True:
        nxt = by_prev.get(current, [])
        if not nxt:
            break
        if len(nxt) > 1:
            return {
                "ok": False,
                "checked": checked,
                "event_count": len(rows),
                "head_hash": current,
                "break_reason": "forked_prev_hash",
                "break_event_id": str(nxt[0].id),
            }
        event = nxt[0]
        marker = (str(event.id), event.occurred_at.isoformat())
        if marker in visited:
            return {
                "ok": False,
                "checked": checked,
                "event_count": len(rows),
                "head_hash": current,
                "break_reason": "cycle",
                "break_event_id": str(event.id),
            }
        payload_hash = sha256_hex(canonical_payload(event.payload or {}))
        if payload_hash != event.payload_hash:
            return {
                "ok": False,
                "checked": checked,
                "event_count": len(rows),
                "head_hash": current,
                "break_reason": "payload_hash_mismatch",
                "break_event_id": str(event.id),
            }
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
            return {
                "ok": False,
                "checked": checked,
                "event_count": len(rows),
                "head_hash": current,
                "break_reason": "event_hash_mismatch",
                "break_event_id": str(event.id),
            }
        if event.prev_hash != current:
            return {
                "ok": False,
                "checked": checked,
                "event_count": len(rows),
                "head_hash": current,
                "break_reason": "prev_hash_mismatch",
                "break_event_id": str(event.id),
            }
        visited.add(marker)
        current = event.event_hash
        checked += 1

    if checked != len(rows):
        return {
            "ok": False,
            "checked": checked,
            "event_count": len(rows),
            "head_hash": current,
            "break_reason": "sequence_break",
            "break_event_id": None,
        }
    return {
        "ok": True,
        "checked": checked,
        "event_count": len(rows),
        "head_hash": current,
        "break_reason": None,
        "break_event_id": None,
    }
