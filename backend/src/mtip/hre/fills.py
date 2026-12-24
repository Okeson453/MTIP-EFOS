"""Realistic simulated fills from observed price and liquidity only."""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from mtip.hre.series import first_bar_at_or_after, parse_decimal, parse_time
from mtip.hre.types import DEFAULT_DELAY_SECONDS, DEFAULT_FEE_BPS, LIQUIDITY_CAP_PCT


def simulate_fill(
    bars: list[dict[str, Any]],
    *,
    signal_at: datetime,
    side: str,
    size_usd: Decimal,
    max_slippage_bps: int,
    fee_bps: Decimal = DEFAULT_FEE_BPS,
    delay_seconds: int = DEFAULT_DELAY_SECONDS,
) -> dict[str, Any]:
    """Fill only from a later observed bar. Missing coverage fails the trade."""
    fill_after = signal_at + timedelta(seconds=delay_seconds)
    bar = first_bar_at_or_after(bars, fill_after)
    delay_ms = delay_seconds * 1000
    if bar is None:
        return _failed("no observed price after the execution delay", delay_ms)
    observed = parse_time(bar.get("observed_at"))
    if observed is None:
        return _failed("fill timestamp is unverified", delay_ms)
    if observed < fill_after:
        return _failed("look-ahead fill blocked", delay_ms)
    price = parse_decimal(bar.get("price_usd"))
    liquidity = parse_decimal(bar.get("liquidity_usd"))
    if price is None or price <= 0:
        return _failed("observed fill price is missing", delay_ms)
    if liquidity is None or liquidity <= 0:
        return _failed("observed liquidity is missing or not positive", delay_ms)
    if size_usd <= 0:
        return _failed("requested size is not positive", delay_ms)
    cap = (liquidity * LIQUIDITY_CAP_PCT).quantize(Decimal("0.00000001"))
    if size_usd > cap:
        return _failed("size exceeds available liquidity at the fill timestamp", delay_ms)
    impact = (size_usd / liquidity) * Decimal("10000")
    slippage = min(Decimal(max_slippage_bps), impact).quantize(Decimal("0.0001"))
    if slippage > Decimal(max_slippage_bps):
        return _failed("slippage exceeds the configured limit", delay_ms)
    slip_frac = slippage / Decimal("10000")
    if side == "buy":
        fill_price = (price * (Decimal("1") + slip_frac)).quantize(Decimal("0.000000000000000001"))
    else:
        fill_price = (price * (Decimal("1") - slip_frac)).quantize(Decimal("0.000000000000000001"))
    if fill_price <= 0:
        return _failed("simulated fill price is not positive", delay_ms)
    fees = (size_usd * fee_bps / Decimal("10000")).quantize(Decimal("0.00000001"))
    quantity = (size_usd / fill_price).quantize(Decimal("0.000000000000000001"))
    actual_delay_ms = int((observed - signal_at).total_seconds() * 1000)
    return {
        "status": "filled",
        "fill_price_usd": fill_price,
        "observed_price_usd": price,
        "quantity": quantity,
        "fees_usd": fees,
        "slippage_bps": slippage,
        "liquidity_usd": liquidity,
        "filled_at": observed,
        "delay_ms": actual_delay_ms,
        "failure_reason": None,
        "source": str(bar.get("source") or "persisted_observation"),
    }


def _failed(reason: str, delay_ms: int) -> dict[str, Any]:
    return {
        "status": "failed",
        "fill_price_usd": None,
        "observed_price_usd": None,
        "quantity": Decimal("0"),
        "fees_usd": None,
        "slippage_bps": None,
        "liquidity_usd": None,
        "filled_at": None,
        "delay_ms": delay_ms,
        "failure_reason": reason,
        "source": None,
    }
