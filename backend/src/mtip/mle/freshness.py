"""Fail-closed freshness checks for quotes and approved proposals."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from mtip.core.time import utcnow


def parse_timestamp(value: object) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed


def quote_is_stale(
    quote: dict[str, Any], *, max_age_seconds: int, now: datetime | None = None
) -> bool:
    quoted_at = parse_timestamp(quote.get("quoted_at"))
    if quoted_at is None:
        return True
    current = now or utcnow()
    return current - quoted_at > timedelta(seconds=max_age_seconds)


def proposal_is_expired(
    created_at: datetime | None,
    *,
    max_age_seconds: int,
    now: datetime | None = None,
) -> bool:
    if created_at is None:
        return True
    current = now or utcnow()
    stamp = created_at if created_at.tzinfo is not None else None
    if stamp is None:
        return True
    return current - stamp > timedelta(seconds=max_age_seconds)
