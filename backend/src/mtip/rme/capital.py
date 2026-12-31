"""CapitalEfficiency sizing and reservation checks. Missing inputs stay unverified."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from mtip.rme.types import RiskLimits

DEFAULT_GAS_RESERVE_USD = Decimal("25")
LIQUIDITY_CAP_PCT = Decimal("0.02")
HIGH_VOLATILITY = Decimal("0.12")


def efficient_size(
    *,
    capital_usd: Decimal | None,
    requested_size_usd: Decimal | None,
    liquidity_usd: Decimal | None,
    volatility: Decimal | None,
    limits: RiskLimits,
) -> dict[str, Any]:
    if capital_usd is None or capital_usd <= 0:
        return {"size_usd": None, "reason": "capital_unavailable", "volatility": "unverified"}
    size = requested_size_usd
    if size is None:
        size = (capital_usd * limits.max_position_pct).quantize(Decimal("0.00000001"))
    if liquidity_usd is None or liquidity_usd <= 0:
        return {"size_usd": None, "reason": "liquidity_unavailable", "volatility": "unverified"}
    liquidity_cap = (liquidity_usd * LIQUIDITY_CAP_PCT).quantize(Decimal("0.00000001"))
    size = min(size, liquidity_cap, (capital_usd * limits.max_position_pct))
    volatility_state = "unverified"
    if volatility is not None:
        volatility_state = "observed"
        if volatility >= HIGH_VOLATILITY:
            size = (size * Decimal("0.50")).quantize(Decimal("0.00000001"))
    size = size.quantize(Decimal("0.00000001"))
    if size <= 0:
        return {
            "size_usd": None,
            "reason": "sized_position_is_zero",
            "volatility": volatility_state,
        }
    return {
        "size_usd": size,
        "reason": None,
        "liquidity_cap_usd": str(liquidity_cap),
        "volatility": volatility_state,
        "gas_reserve_usd": str(limits.gas_reserve_usd or DEFAULT_GAS_RESERVE_USD),
    }


def reserve_allows(
    *,
    capital_usd: Decimal | None,
    exposure_usd: Decimal,
    size_usd: Decimal,
    gas_reserve_usd: Decimal,
) -> bool:
    if capital_usd is None:
        return False
    return capital_usd - exposure_usd - size_usd >= gas_reserve_usd
