"""Adaptive regime strategies. Shorts stay blocked unless a venue supports short exposure."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from mtip.mse.indicators import compute_indicators

LONG_FAMILIES = frozenset({"chase_high", "falling_knife"})
SHORT_FAMILIES = frozenset({"short_hype", "short_breakdown"})
ADAPTIVE_FAMILIES = LONG_FAMILIES | SHORT_FAMILIES

REGIME_SELECTION: dict[str, tuple[str, ...]] = {
    "bull": ("smart_money", "independent", "hybrid", "chase_high"),
    "bear": ("falling_knife", "short_breakdown"),
    "sideways": ("falling_knife", "hybrid"),
    "high_volatility": ("falling_knife",),
    "low_liquidity": (),
    "crash_stress": (),
    "unknown": (),
}


def venue_supports_short(chain_slug: str | None) -> bool:
    """Current Solana and EVM adapters are spot venues. None of them support short exposure."""
    del chain_slug
    return False


def selected_families(regime: str, *, short_supported: bool) -> tuple[str, ...]:
    chosen = REGIME_SELECTION.get(regime, ())
    if short_supported:
        return chosen
    return tuple(family for family in chosen if family not in SHORT_FAMILIES)


def evaluate_adaptive(
    family: str,
    bars: list[dict[str, Any]],
    *,
    regime: str,
    mcie_verdict: str | None,
    market_data_reliable: bool,
    short_supported: bool,
) -> dict[str, Any]:
    indicators = compute_indicators(bars)
    reasons = list(indicators.get("reasons") or [])
    selected = family in selected_families(regime, short_supported=short_supported)
    if not market_data_reliable:
        reasons.append("market-data integrity check failed")
    if mcie_verdict != "pass":
        reasons.append("MCIE security verdict is not pass")
    if not indicators.get("sufficient"):
        reasons.append("insufficient verified price bars")
    if family in SHORT_FAMILIES and not short_supported:
        reasons.append("venue_short_unsupported")
    if not selected:
        reasons.append("strategy_not_selected_for_regime")

    entry = False
    exit_signal = bool(indicators.get("exit"))
    prices = _prices(bars)
    if family == "chase_high":
        entry = bool(
            indicators.get("momentum_breakout")
            and indicators.get("volume_expansion")
            and indicators.get("market_structure") != "lower_lows"
        )
        exit_signal = bool(indicators.get("momentum_breakout") is False and indicators.get("exit"))
    elif family == "falling_knife" and len(prices) >= 4:
        peak = max(prices[:-1])
        drop = (prices[-1] - peak) / peak if peak > 0 else None
        liquidity_change = indicators.get("liquidity_change")
        liquidity_ok = liquidity_change is None or Decimal(str(liquidity_change)) > Decimal("-0.15")
        entry = bool(drop is not None and drop <= Decimal("-0.12") and liquidity_ok)
        exit_signal = bool(prices[-1] >= peak * Decimal("0.97") or indicators.get("exit"))
        if drop is not None:
            reasons.append(f"observed_drop {drop}")
    elif family == "short_hype" and len(prices) >= 4:
        runup = (prices[-1] - prices[0]) / prices[0] if prices[0] > 0 else None
        entry = bool(
            runup is not None and runup >= Decimal("0.25") and indicators.get("volume_expansion")
        )
        exit_signal = bool(indicators.get("distribution") or indicators.get("exit"))
    elif family == "short_breakdown":
        entry = bool(indicators.get("market_structure") == "lower_lows")
        exit_signal = bool(indicators.get("market_structure") != "lower_lows")

    executable = bool(
        entry
        and selected
        and mcie_verdict == "pass"
        and market_data_reliable
        and indicators.get("sufficient")
        and (family not in SHORT_FAMILIES or short_supported)
    )
    if executable:
        direction = "sell" if family in SHORT_FAMILIES else "buy"
    elif exit_signal:
        direction = "exit"
    else:
        direction = "blocked" if reasons else "watch"
    return {
        "family": family,
        "direction": direction,
        "entry": entry,
        "exit": exit_signal,
        "trade_candidate": executable and family in LONG_FAMILIES,
        "viable": executable,
        "selected": selected,
        "short_supported": short_supported,
        "regime": regime,
        "indicators": indicators,
        "reasons": reasons,
        "fail_closed": True,
    }


def _prices(bars: list[dict[str, Any]]) -> list[Decimal]:
    values: list[Decimal] = []
    for bar in bars:
        raw = bar.get("price_usd")
        if raw is None or raw == "":
            continue
        values.append(Decimal(str(raw)))
    return values
