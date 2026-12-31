"""Actionable security alerts with event identifiers and evidence."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.aal.persist import AalStore
from mtip.core.time import utcnow
from mtip.db.models.audit import Notification
from mtip.logging import get_logger

logger = get_logger(__name__)


async def raise_security_alert(
    session: AsyncSession,
    *,
    event_type: str,
    title: str,
    body: str,
    severity: str = "critical",
    evidence: dict[str, Any] | None = None,
    dedupe_key: str | None = None,
) -> str:
    event_id = str(uuid.uuid4())
    safe_evidence = _sanitize(evidence or {})
    key = (dedupe_key or f"security:{event_type}:{event_id}")[:128]
    existing = await session.scalar(select(Notification).where(Notification.dedupe_key == key))
    if existing is None:
        session.add(
            Notification(
                channel="dashboard",
                severity=severity if severity in {"info", "warning", "critical"} else "warning",
                title=title[:255],
                body=f"{body} Event {event_id}."[:4096],
                status="pending",
                category="security",
                dedupe_key=key,
                source="security",
            )
        )
        await session.flush()
        alert = await session.scalar(select(Notification).where(Notification.dedupe_key == key))
    else:
        alert = existing
    await AalStore(session).record_event(
        category="security",
        severity=severity if severity in {"info", "warning", "critical"} else "warning",
        source="security",
        title=title[:255],
        body=body[:4096],
        alert_id=alert.id if alert is not None else None,
        result_label=None,
        payload={"event_id": event_id, "event_type": event_type, "evidence": safe_evidence},
    )
    logger.warning(
        "security_alert",
        event_id=event_id,
        event_type=event_type,
        severity=severity,
    )
    return event_id


def _sanitize(evidence: dict[str, Any]) -> dict[str, Any]:
    blocked = ("private", "secret", "seed", "password", "token", "authorization")
    cleaned: dict[str, Any] = {}
    for key, value in evidence.items():
        lowered = str(key).lower()
        if any(marker in lowered for marker in blocked):
            cleaned[key] = "[redacted]"
        else:
            cleaned[key] = value
    cleaned["recorded_at"] = utcnow().isoformat()
    return cleaned
