"""Strategy A: qualified smart-money following without blind copying."""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from mtip.core.time import utcnow
from mtip.mse.types import QUALIFIED_CLASSIFICATIONS


def wallet_is_qualified(
    *,
    wallet_complete: bool,
    performance_complete: bool,
    profitable: bool,
    includes_unrealized_only: bool,
    classifications: list[str],
) -> bool:
    if not wallet_complete or not performance_complete:
        return False
    if not profitable or includes_unrealized_only:
        return False
    return bool(QUALIFIED_CLASSIFICATIONS.intersection(classifications))


def evaluate_smart_money_entry(
    *,
    qualified: bool,
    purchase_observed: bool,
    purchased_at: datetime | None,
    mcie_verdict: str | None,
    market_data_reliable: bool,
    liquidity_usd: Decimal | None,
    price_usd: Decimal | None,
    entry_price_usd: Decimal | None,
    max_age_hours: int = 24,
    max_extension: Decimal = Decimal("0.35"),
    now: datetime | None = None,
) -> dict[str, Any]:
    reasons: list[str] = []
    if not qualified:
        reasons.append("wallet is not a complete realized-profitable qualified wallet")
    if not purchase_observed:
        reasons.append("no verified token purchase was observed")
    if not market_data_reliable:
        reasons.append("market-data integrity check failed")
    if mcie_verdict != "pass":
        reasons.append("MCIE security verdict is not pass")
    if liquidity_usd is None:
        reasons.append("current liquidity is unverified")
    elif liquidity_usd <= 0:
        reasons.append("current liquidity is not positive")
    if price_usd is None:
        reasons.append("current price is unverified")

    clock = now or utcnow()
    age_hours = None
    stale = False
    if purchased_at is not None:
        age = clock - purchased_at
        age_hours = Decimal(str(age.total_seconds())) / Decimal("3600")
        stale = age > timedelta(hours=max_age_hours)
        if stale:
            reasons.append("entry timing is stale; the original purchase is no longer current")
    elif purchase_observed:
        reasons.append("purchase timestamp is unverified")

    extended = False
    if price_usd is not None and entry_price_usd is not None and entry_price_usd > 0:
        extension = (price_usd - entry_price_usd) / entry_price_usd
        extended = extension > max_extension
        if extended:
            reasons.append("price has already extended beyond the original entry")

    viable = not reasons
    direction = "buy" if viable else "blocked"
    if not qualified or not purchase_observed:
        direction = "blocked"
    return {
        "family": "smart_money",
        "qualified": qualified,
        "purchase_observed": purchase_observed,
        "viable": viable,
        "direction": direction,
        "blind_copy": False,
        "age_hours": str(age_hours) if age_hours is not None else None,
        "stale": stale,
        "extended": extended,
        "reasons": reasons,
        "liquidity_usd": str(liquidity_usd) if liquidity_usd is not None else None,
        "price_usd": str(price_usd) if price_usd is not None else None,
    }


def evaluate_smart_money_exit(
    *,
    purchase_observed: bool,
    qualified_wallet_sold: bool,
    mcie_verdict: str | None,
    liquidity_usd: Decimal | None,
) -> dict[str, Any]:
    reasons: list[str] = []
    if not purchase_observed:
        return {
            "exit": False,
            "direction": "blocked",
            "reasons": ["no verified qualified-wallet purchase is available to exit"],
        }
    if qualified_wallet_sold:
        reasons.append("qualified wallet sold the token")
    if mcie_verdict != "pass":
        reasons.append("token security is no longer pass")
    if liquidity_usd is None or liquidity_usd <= 0:
        reasons.append("liquidity collapsed or is unverified")
    return {
        "exit": bool(reasons),
        "direction": "exit" if reasons else "hold",
        "reasons": reasons,
        "blind_copy": False,
    }


def risk_adjusted_size(
    *,
    max_position_pct: Decimal,
    liquidity_usd: Decimal | None,
    confidence: Decimal | None,
    liquidity_cap_pct: Decimal = Decimal("0.02"),
) -> dict[str, Any]:
    if liquidity_usd is None or liquidity_usd <= 0:
        return {
            "size_fraction": None,
            "blocked": True,
            "reason": "liquidity unverified; sizing inputs are withheld",
        }
    scale = confidence if confidence is not None else Decimal("0.25")
    if scale < 0:
        scale = Decimal("0")
    if scale > 1:
        scale = Decimal("1")
    size = max_position_pct * scale
    liquidity_cap = liquidity_cap_pct
    if size > liquidity_cap:
        size = liquidity_cap
    return {
        "size_fraction": str(size),
        "max_position_pct": str(max_position_pct),
        "liquidity_cap_pct": str(liquidity_cap_pct),
        "confidence_scale": str(scale),
        "blocked": False,
        "never_copy_full_wallet_size": True,
    }
