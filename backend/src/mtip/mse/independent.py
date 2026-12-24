"""Strategy B: independent quantitative entry and exit evaluation."""

from __future__ import annotations

from typing import Any

from mtip.mse.indicators import compute_indicators


def evaluate_independent(
    bars: list[dict[str, Any]],
    *,
    mcie_verdict: str | None,
    market_data_reliable: bool,
) -> dict[str, Any]:
    indicators = compute_indicators(bars)
    reasons = list(indicators.get("reasons") or [])
    if not market_data_reliable:
        reasons.append("market-data integrity check failed")
    if not indicators.get("sufficient"):
        return {
            "family": "independent",
            "direction": "blocked",
            "entry": False,
            "exit": False,
            "trade_candidate": False,
            "indicators": indicators,
            "reasons": reasons or ["insufficient verified price bars"],
        }

    entry = bool(indicators.get("entry"))
    exit_signal = bool(indicators.get("exit"))
    trade_candidate = bool(entry and mcie_verdict == "pass" and market_data_reliable)
    if exit_signal and not entry:
        direction = "exit"
        if indicators.get("distribution"):
            reasons.append("distribution detected")
        if indicators.get("liquidity_change") is not None:
            reasons.append(f"liquidity change {indicators['liquidity_change']}")
        if indicators.get("volatility") is not None:
            reasons.append(f"volatility {indicators['volatility']}")
        if indicators.get("market_structure"):
            reasons.append(f"market structure {indicators['market_structure']}")
        reasons.append("explicit exit conditions are met")
    elif trade_candidate:
        direction = "buy"
    elif entry:
        direction = "watch"
        reasons.append("quantitative entry fired but security or integrity is not verified")
    else:
        direction = "watch"
        reasons.append("explicit entry conditions are not met")
    return {
        "family": "independent",
        "direction": direction,
        "entry": entry,
        "exit": exit_signal,
        "trade_candidate": trade_candidate,
        "indicators": indicators,
        "reasons": reasons,
        "mcie_verdict": mcie_verdict,
    }
