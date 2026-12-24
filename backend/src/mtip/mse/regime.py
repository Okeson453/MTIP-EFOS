"""Deterministic market-regime classification from verified observations."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from statistics import median
from typing import Any

from mtip.mse.types import MIN_REGIME_BARS, MIN_REGIME_TOKENS


def _dec(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def _returns(prices: list[Decimal]) -> list[Decimal]:
    out: list[Decimal] = []
    for previous, current in zip(prices, prices[1:], strict=False):
        if previous <= 0:
            continue
        out.append((current - previous) / previous)
    return out


def classify_regime(
    series_by_token: dict[str, list[dict[str, Any]]],
    *,
    min_liquidity_usd: Decimal = Decimal("5000"),
) -> dict[str, Any]:
    """Classify the current regime. Insufficient verified bars stay unknown."""
    token_returns: list[Decimal] = []
    liquidities: list[Decimal] = []
    volatilities: list[Decimal] = []
    usable_tokens = 0
    for bars in series_by_token.values():
        prices = [price for bar in bars if (price := _dec(bar.get("price_usd"))) is not None]
        liqs = [liq for bar in bars if (liq := _dec(bar.get("liquidity_usd"))) is not None]
        if liqs:
            liquidities.append(liqs[-1])
        if len(prices) < MIN_REGIME_BARS:
            continue
        rets = _returns(prices)
        if not rets:
            continue
        usable_tokens += 1
        token_returns.append(sum(rets, Decimal("0")) / Decimal(len(rets)))
        mean = sum(rets, Decimal("0")) / Decimal(len(rets))
        variance = sum((item - mean) ** 2 for item in rets) / Decimal(len(rets))
        volatilities.append(variance.sqrt())

    detail: dict[str, Any] = {
        "usable_tokens": usable_tokens,
        "liquidity_samples": len(liquidities),
        "min_tokens": MIN_REGIME_TOKENS,
        "min_bars": MIN_REGIME_BARS,
    }
    if usable_tokens < MIN_REGIME_TOKENS and len(liquidities) < MIN_REGIME_TOKENS:
        return {
            "regime": "unknown",
            "confidence": None,
            "detail": {**detail, "reason": "insufficient verified market observations"},
        }

    median_return = Decimal(str(median(token_returns))) if token_returns else None
    median_vol = Decimal(str(median(volatilities))) if volatilities else None
    median_liq = Decimal(str(median(liquidities))) if liquidities else None
    detail.update(
        {
            "median_return": str(median_return) if median_return is not None else None,
            "median_volatility": str(median_vol) if median_vol is not None else None,
            "median_liquidity_usd": str(median_liq) if median_liq is not None else None,
        }
    )

    if (
        median_return is not None
        and median_vol is not None
        and median_return <= Decimal("-0.08")
        and median_vol >= Decimal("0.06")
    ):
        regime = "crash_stress"
    elif median_vol is not None and median_vol >= Decimal("0.08"):
        regime = "high_volatility"
    elif median_liq is not None and median_liq < min_liquidity_usd:
        regime = "low_liquidity"
    elif median_return is None:
        regime = "unknown"
    elif median_return >= Decimal("0.02"):
        regime = "bull"
    elif median_return <= Decimal("-0.02"):
        regime = "bear"
    else:
        regime = "sideways"

    confidence = None
    if regime != "unknown":
        confidence = min(Decimal("0.95"), Decimal(usable_tokens) / Decimal("12"))
        if usable_tokens < MIN_REGIME_TOKENS:
            confidence = min(confidence, Decimal("0.35"))
    return {"regime": regime, "confidence": confidence, "detail": detail}
