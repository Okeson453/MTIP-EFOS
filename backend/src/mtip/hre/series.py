"""Point-in-time market series. Future observations are never visible."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any


def parse_decimal(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def parse_time(value: object) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def bars_as_of(bars: list[dict[str, Any]], as_of: datetime) -> list[dict[str, Any]]:
    """Return only observations at or before the replay timestamp."""
    visible: list[dict[str, Any]] = []
    for bar in bars:
        observed = parse_time(bar.get("observed_at"))
        if observed is None or observed > as_of:
            continue
        visible.append(bar)
    return visible


def first_bar_at_or_after(bars: list[dict[str, Any]], when: datetime) -> dict[str, Any] | None:
    for bar in bars:
        observed = parse_time(bar.get("observed_at"))
        if observed is None or observed < when:
            continue
        if parse_decimal(bar.get("price_usd")) is None:
            continue
        return bar
    return None


def last_priced_bar(bars: list[dict[str, Any]]) -> dict[str, Any] | None:
    for bar in reversed(bars):
        if parse_decimal(bar.get("price_usd")) is not None:
            return dict(bar)
    return None


def priced_bars(bars: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [bar for bar in bars if parse_decimal(bar.get("price_usd")) is not None]
