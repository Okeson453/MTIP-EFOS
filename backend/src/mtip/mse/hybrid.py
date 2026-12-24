"""Strategy C: hybrid intelligence. Unverified security fails closed."""

from __future__ import annotations

from decimal import Decimal
from typing import Any


def evaluate_hybrid(
    *,
    mcie_verdict: str | None,
    market_data_reliable: bool,
    liquidity_usd: Decimal | None,
    volume_60m_usd: Decimal | None,
    smart_money: dict[str, Any],
    independent: dict[str, Any],
    top10_pct_ex_infra: Decimal | None,
    top10_max_pct: Decimal,
    wie_cluster_risk: bool,
    htis_trader_quality: Decimal | None,
) -> dict[str, Any]:
    reasons: list[str] = []
    if not market_data_reliable:
        reasons.append("market-data integrity check failed")
    if mcie_verdict != "pass":
        reasons.append("MCIE security verdict is not pass")
    if liquidity_usd is None:
        reasons.append("liquidity is unverified")
    if volume_60m_usd is None:
        reasons.append("volume is unverified")
    if top10_pct_ex_infra is not None and top10_pct_ex_infra > top10_max_pct:
        reasons.append("verified holder concentration exceeds the screening threshold")
    if wie_cluster_risk:
        reasons.append("WIE evidence shows coordinated or clustered holder risk")

    smart_ok = bool(smart_money.get("viable"))
    independent_ok = bool(independent.get("trade_candidate"))
    if not smart_ok and not independent_ok:
        reasons.append("neither a qualified wallet signal nor an independent entry is present")
    if independent.get("exit"):
        reasons.append("independent analysis currently signals exit")

    viable = not reasons
    confidence_parts: list[Decimal] = []
    if smart_ok:
        confidence_parts.append(Decimal("0.70"))
    if independent_ok:
        confidence_parts.append(Decimal("0.65"))
    if htis_trader_quality is not None:
        confidence_parts.append(htis_trader_quality)
    confidence = None
    if confidence_parts:
        confidence = sum(confidence_parts, Decimal("0")) / Decimal(len(confidence_parts))
    return {
        "family": "hybrid",
        "direction": "buy" if viable else "blocked",
        "viable": viable,
        "smart_money_viable": smart_ok,
        "independent_trade_candidate": independent_ok,
        "confidence": str(confidence) if confidence is not None else None,
        "reasons": reasons,
        "fail_closed": True,
    }
