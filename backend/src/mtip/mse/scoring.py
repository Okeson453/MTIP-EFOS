"""Fail-closed opportunity scoring. Required integrity failures yield a null score."""

from __future__ import annotations

from decimal import Decimal
from typing import Any


def _clamp(value: Decimal) -> Decimal:
    if value < 0:
        return Decimal("0")
    if value > 1:
        return Decimal("1")
    return value


def score_opportunity(
    *,
    mcie_verdict: str | None,
    market_data_reliable: bool,
    price_usd: Decimal | None,
    liquidity_usd: Decimal | None,
    volume_60m_usd: Decimal | None,
    min_volume_usd: Decimal,
    top10_pct_ex_infra: Decimal | None,
    top10_max_pct: Decimal,
    momentum: Decimal | None,
    qualified_smart_money: bool,
    wie_cluster_risk: bool,
    htis_quality: Decimal | None,
) -> dict[str, Any]:
    reasons: list[str] = []
    if not market_data_reliable:
        reasons.append("market-data integrity check failed")
    if mcie_verdict != "pass":
        reasons.append("MCIE security verdict is not pass")
    if price_usd is None:
        reasons.append("price is unverified")
    if liquidity_usd is None:
        reasons.append("liquidity is unverified")
    if volume_60m_usd is None:
        reasons.append("volume is unverified")
    if reasons:
        return {
            "score": None,
            "status": "blocked",
            "reasons": reasons,
            "components": {},
            "fail_closed": True,
        }

    assert liquidity_usd is not None
    assert volume_60m_usd is not None
    components: dict[str, str] = {
        "security": "1",
        "liquidity": str(_clamp(liquidity_usd / Decimal("100000"))),
        "volume": str(_clamp(volume_60m_usd / max(min_volume_usd, Decimal("1")))),
    }
    weights: dict[str, Decimal] = {
        "security": Decimal("0.30"),
        "liquidity": Decimal("0.20"),
        "volume": Decimal("0.15"),
    }
    if top10_pct_ex_infra is not None and top10_max_pct > 0:
        holder = _clamp(Decimal("1") - (top10_pct_ex_infra / top10_max_pct) * Decimal("0.5"))
        components["holders"] = str(holder)
        weights["holders"] = Decimal("0.10")
    if momentum is not None:
        components["momentum"] = str(_clamp((momentum + Decimal("0.10")) / Decimal("0.20")))
        weights["momentum"] = Decimal("0.10")
    if qualified_smart_money:
        components["smart_money"] = "1"
        weights["smart_money"] = Decimal("0.10")
    if wie_cluster_risk:
        components["cluster_risk"] = "0.20"
        weights["cluster_risk"] = Decimal("0.05")
    if htis_quality is not None:
        components["htis"] = str(_clamp(htis_quality))
        weights["htis"] = Decimal("0.05")

    total_weight = sum(weights.values(), Decimal("0"))
    weighted = sum(
        (Decimal(components[name]) * weight for name, weight in weights.items()),
        Decimal("0"),
    )
    score = _clamp(weighted / total_weight) if total_weight > 0 else None
    return {
        "score": str(score) if score is not None else None,
        "status": "scored" if score is not None else "blocked",
        "reasons": [],
        "components": components,
        "fail_closed": True,
    }
