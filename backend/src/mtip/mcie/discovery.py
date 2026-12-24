"""Discovery processors over ingested records and live market observations."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

NARRATIVE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "christmas": ("christmas", "xmas", "santa", "rudolph", "noel"),
    "animal": ("dog", "cat", "frog", "pepe", "inu", "bear"),
    "ai": ("ai", "gpt", "agent", "bot"),
    "political": ("trump", "biden", "maga"),
    "food": ("pizza", "burger", "coffee"),
}


def _decimal(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def tag_narratives(symbol: str | None, name: str | None) -> list[str]:
    text = f"{symbol or ''} {name or ''}".lower()
    tags = [
        label for label, words in NARRATIVE_KEYWORDS.items() if any(word in text for word in words)
    ]
    return tags


def volume_acceleration(
    current_h1: object,
    previous_h1: object,
    *,
    min_ratio: Decimal = Decimal("2"),
) -> dict[str, Any] | None:
    current = _decimal(current_h1)
    previous = _decimal(previous_h1)
    if current is None or previous is None or previous <= 0:
        return None
    ratio = current / previous
    if ratio < min_ratio:
        return None
    return {
        "current_volume_60m_usd": str(current),
        "previous_volume_60m_usd": str(previous),
        "ratio": str(ratio),
    }


def unusual_flow(buys: object, sells: object, *, min_trades: int = 8) -> dict[str, Any] | None:
    if not isinstance(buys, int) or not isinstance(sells, int):
        return None
    buy_count = buys
    sell_count = sells
    total = buy_count + sell_count
    if total < min_trades:
        return None
    if buy_count >= sell_count * 3:
        return {"side": "buy", "buys": buy_count, "sells": sell_count, "trades": total}
    if sell_count >= buy_count * 3:
        return {"side": "sell", "buys": buy_count, "sells": sell_count, "trades": total}
    return None


def liquidity_change(
    current: object,
    previous: object,
    *,
    min_pct: Decimal = Decimal("0.25"),
) -> dict[str, Any] | None:
    now = _decimal(current)
    before = _decimal(previous)
    if now is None or before is None or before <= 0:
        return None
    delta = (now - before) / before
    if abs(delta) < min_pct:
        return None
    return {
        "direction": "addition" if delta > 0 else "removal",
        "previous_liquidity_usd": str(before),
        "current_liquidity_usd": str(now),
        "change_pct": str(delta),
    }


def migration_status(
    *,
    launchpad: str | None,
    pump_complete: bool | None,
    venues: list[str],
) -> dict[str, Any]:
    dex_venues = [venue for venue in venues if venue not in {"pumpfun", "pump.fun", "bonk.fun"}]
    migrated = bool(pump_complete) or (launchpad in {"pump.fun", "bonk.fun"} and bool(dex_venues))
    return {
        "launchpad": launchpad,
        "pump_complete": pump_complete,
        "dex_venues": dex_venues,
        "migrated": migrated if launchpad in {"pump.fun", "bonk.fun"} else None,
        "status": ("migrated" if migrated else "launchpad" if launchpad else "unknown"),
    }


def early_activity(
    pair_created_at_ms: object, *, now: datetime | None = None
) -> dict[str, Any] | None:
    if not isinstance(pair_created_at_ms, int):
        return None
    created = datetime.fromtimestamp(pair_created_at_ms / 1000, tz=UTC)
    observed = now or datetime.now(UTC)
    age_minutes = (observed - created).total_seconds() / 60
    if age_minutes < 0 or age_minutes > 60:
        return None
    return {"pair_created_at": created.isoformat(), "age_minutes": round(age_minutes, 2)}
