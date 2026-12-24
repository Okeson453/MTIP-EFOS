"""Deterministic position sizing. Agents never choose size."""

from __future__ import annotations

from decimal import Decimal

from mtip.rme.types import RiskLimits


def size_position(
    *,
    capital_usd: Decimal | None,
    requested_size_usd: Decimal | None,
    limits: RiskLimits,
) -> tuple[Decimal | None, str | None]:
    """Return (size, rejection_reason). Missing capital fails closed."""
    if capital_usd is None or capital_usd <= 0:
        return None, "capital_unavailable"
    max_size = (capital_usd * limits.max_position_pct).quantize(Decimal("0.00000001"))
    if max_size <= 0:
        return None, "max_position_size_is_zero"
    if requested_size_usd is None:
        return max_size, None
    if requested_size_usd <= 0:
        return None, "requested_size_must_be_positive"
    sized = min(requested_size_usd, max_size).quantize(Decimal("0.00000001"))
    if sized <= 0:
        return None, "sized_position_is_zero"
    return sized, None
