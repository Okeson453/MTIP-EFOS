"""Deterministic quantitative indicators. Missing bars never invent a signal."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from statistics import median
from typing import Any

from mtip.mse.types import MIN_BARS


def _dec(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def _series(bars: list[dict[str, Any]], key: str) -> list[Decimal]:
    values: list[Decimal] = []
    for bar in bars:
        parsed = _dec(bar.get(key))
        if parsed is not None:
            values.append(parsed)
    return values


def compute_indicators(bars: list[dict[str, Any]]) -> dict[str, Any]:
    prices = _series(bars, "price_usd")
    volumes = _series(bars, "volume_60m_usd")
    liquidities = _series(bars, "liquidity_usd")
    result: dict[str, Any] = {
        "bars": len(bars),
        "priced_bars": len(prices),
        "volume_bars": len(volumes),
        "liquidity_bars": len(liquidities),
        "sufficient": len(prices) >= MIN_BARS,
        "momentum_breakout": False,
        "volume_expansion": False,
        "liquidity_change": None,
        "unusual_buying_pressure": False,
        "market_structure": "unknown",
        "volatility": None,
        "accumulation": False,
        "distribution": False,
        "entry": False,
        "exit": False,
        "reasons": [],
    }
    if len(prices) < MIN_BARS:
        result["reasons"].append("insufficient verified price bars")
        return result

    prior_high = max(prices[:-1])
    last = prices[-1]
    first = prices[0]
    momentum_breakout = last > prior_high * Decimal("1.05")
    momentum_fade = last < prices[-2] and last < prior_high * Decimal("0.97")

    volume_expansion = False
    if len(volumes) >= MIN_BARS:
        prior_median = Decimal(str(median(volumes[:-1])))
        volume_expansion = prior_median > 0 and volumes[-1] > prior_median * Decimal("1.5")
    else:
        result["reasons"].append("insufficient verified volume bars")

    liquidity_change = None
    liquidity_collapsing = False
    liquidity_drop = False
    if len(liquidities) >= 2 and liquidities[-2] > 0:
        liquidity_change = (liquidities[-1] - liquidities[-2]) / liquidities[-2]
        liquidity_collapsing = liquidity_change <= Decimal("-0.25")
        liquidity_drop = liquidity_change <= Decimal("-0.15")
    else:
        result["reasons"].append("insufficient verified liquidity bars")

    price_up = last > prices[-2]
    unusual_buying = bool(volume_expansion and price_up and not liquidity_collapsing)

    higher_highs = prices[-1] > prices[-3] > prices[-5]
    lower_lows = prices[-1] < prices[-3] < prices[-5]
    if higher_highs:
        structure = "higher_highs"
    elif lower_lows:
        structure = "lower_lows"
    else:
        structure = "range"

    returns = [
        (current - previous) / previous
        for previous, current in zip(prices, prices[1:], strict=False)
        if previous > 0
    ]
    volatility = None
    if returns:
        mean = sum(returns, Decimal("0")) / Decimal(len(returns))
        variance = sum((item - mean) ** 2 for item in returns) / Decimal(len(returns))
        volatility = variance.sqrt()

    accumulation = bool(price_up and volume_expansion and last >= first)
    distribution = bool((not price_up) and volume_expansion and last <= first)
    volatility_spike = volatility is not None and volatility >= Decimal("0.12")

    entry = bool(
        momentum_breakout
        and volume_expansion
        and not liquidity_collapsing
        and unusual_buying
        and structure != "lower_lows"
    )
    exit_signal = bool(momentum_fade or distribution or liquidity_drop or volatility_spike)

    result.update(
        {
            "momentum_breakout": momentum_breakout,
            "volume_expansion": volume_expansion,
            "liquidity_change": str(liquidity_change) if liquidity_change is not None else None,
            "unusual_buying_pressure": unusual_buying,
            "market_structure": structure,
            "volatility": str(volatility) if volatility is not None else None,
            "accumulation": accumulation,
            "distribution": distribution,
            "entry": entry,
            "exit": exit_signal,
            "last_price_usd": str(last),
        }
    )
    return result
