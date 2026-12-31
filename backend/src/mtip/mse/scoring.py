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
    social_verdict: str | None = None,
    lifecycle_stage: str | None = None,
    wallet_reliability: Decimal | None = None,
    exit_liquidity_usd: Decimal | None = None,
    adversarial_high_risk: bool = False,
    adversarial_assessed: bool = True,
    weights: dict[str, Decimal] | None = None,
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
    if social_verdict == "artificial":
        reasons.append("social authenticity verdict is artificial")
    if not adversarial_assessed:
        reasons.append("adversarial assessment is missing")
    if adversarial_high_risk:
        reasons.append("adversarial market risk is high")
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
    default_weights: dict[str, Decimal] = {
        "security": Decimal("0.30"),
        "liquidity": Decimal("0.20"),
        "volume": Decimal("0.15"),
    }
    configured = weights or {}
    if top10_pct_ex_infra is not None and top10_max_pct > 0:
        holder = _clamp(Decimal("1") - (top10_pct_ex_infra / top10_max_pct) * Decimal("0.5"))
        components["holders"] = str(holder)
        default_weights["holders"] = Decimal("0.10")
    if momentum is not None:
        components["momentum"] = str(_clamp((momentum + Decimal("0.10")) / Decimal("0.20")))
        default_weights["momentum"] = Decimal("0.10")
    if qualified_smart_money:
        components["smart_money"] = "1"
        default_weights["smart_money"] = Decimal("0.10")
    if wie_cluster_risk:
        components["cluster_risk"] = "0.20"
        default_weights["cluster_risk"] = Decimal("0.05")
    if htis_quality is not None:
        components["htis"] = str(_clamp(htis_quality))
        default_weights["htis"] = Decimal("0.05")
    if social_verdict == "observed":
        components["social"] = "0.70"
        default_weights["social"] = Decimal("0.05")
    if lifecycle_stage in {
        "launch",
        "newly_launched",
        "early_bonding_curve",
        "developing_bonding_curve",
        "accumulation",
        "expansion",
        "expanding",
        "graduated",
        "pumpswap_active",
        "near_graduation",
    }:
        components["lifecycle"] = (
            "0.60" if lifecycle_stage in {"launch", "newly_launched"} else "0.80"
        )
        default_weights["lifecycle"] = Decimal("0.05")
    elif lifecycle_stage in {
        "distribution",
        "distributing",
        "decline",
        "declining",
        "abandoned_or_inactive",
    }:
        components["lifecycle"] = "0.20"
        default_weights["lifecycle"] = Decimal("0.05")
    if wallet_reliability is not None:
        components["wallet_reliability"] = str(_clamp(wallet_reliability))
        default_weights["wallet_reliability"] = Decimal("0.05")
    exit_liquidity = exit_liquidity_usd if exit_liquidity_usd is not None else liquidity_usd
    if exit_liquidity is not None:
        components["exit_feasibility"] = str(_clamp(exit_liquidity / Decimal("50000")))
        default_weights["exit_feasibility"] = Decimal("0.05")
    weights = {
        name: configured.get(name, default_weights[name])
        for name in default_weights
        if name in components
    }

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
        "weights": {name: str(weight) for name, weight in weights.items()},
        "confidence": str(score) if score is not None else None,
        "probability_of_profit": None,
        "fail_closed": True,
        "note": "Opportunity scores are explainable rankings, not probabilities of profit.",
    }
