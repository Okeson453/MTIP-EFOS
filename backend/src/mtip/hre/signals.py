"""Point-in-time MSE family evaluation. Future MCIE verdicts are unused."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from mtip.hre.series import bars_as_of, parse_decimal, parse_time
from mtip.mse.hybrid import evaluate_hybrid
from mtip.mse.independent import evaluate_independent
from mtip.mse.smart_money import evaluate_smart_money_entry


def point_in_time_verdict(
    *,
    verdict: str | None,
    assessed_at: datetime | None,
    as_of: datetime,
) -> str | None:
    if verdict is None or assessed_at is None:
        return None
    if assessed_at > as_of:
        return None
    return verdict


def evaluate_family(
    family: str,
    *,
    bars: list[dict[str, Any]],
    as_of: datetime,
    mcie_verdict: str | None,
    market_data_reliable: bool,
    liquidity_usd: Decimal | None,
    volume_60m_usd: Decimal | None,
    smart_money: dict[str, Any] | None = None,
    top10_pct_ex_infra: Decimal | None = None,
    top10_max_pct: Decimal = Decimal("0.25"),
) -> dict[str, Any]:
    visible = bars_as_of(bars, as_of)
    independent = evaluate_independent(
        visible,
        mcie_verdict=mcie_verdict,
        market_data_reliable=market_data_reliable,
    )
    smart = smart_money or {
        "family": "smart_money",
        "viable": False,
        "direction": "blocked",
        "reasons": ["no point-in-time qualified wallet purchase"],
    }
    if family == "independent":
        return independent
    if family == "smart_money":
        return smart
    if family in {"chase_high", "falling_knife", "short_hype", "short_breakdown"}:
        from mtip.mse.adaptive import evaluate_adaptive

        research_regime = {
            "chase_high": "bull",
            "falling_knife": "sideways",
            "short_hype": "bull",
            "short_breakdown": "bear",
        }[family]
        return evaluate_adaptive(
            family,
            visible,
            regime=research_regime,
            mcie_verdict=mcie_verdict,
            market_data_reliable=market_data_reliable,
            short_supported=False,
        )
    return evaluate_hybrid(
        mcie_verdict=mcie_verdict,
        market_data_reliable=market_data_reliable,
        liquidity_usd=liquidity_usd,
        volume_60m_usd=volume_60m_usd,
        smart_money=smart,
        independent=independent,
        top10_pct_ex_infra=top10_pct_ex_infra,
        top10_max_pct=top10_max_pct,
        wie_cluster_risk=False,
        htis_trader_quality=None,
    )


def wants_entry(family: str, evaluation: dict[str, Any]) -> bool:
    if family in {"independent", "chase_high", "falling_knife"}:
        return bool(evaluation.get("trade_candidate"))
    if family in {"short_hype", "short_breakdown"}:
        return False
    return bool(evaluation.get("viable"))


def wants_exit(family: str, evaluation: dict[str, Any], independent: dict[str, Any]) -> bool:
    if family == "independent":
        return bool(evaluation.get("exit"))
    if independent.get("exit"):
        return True
    return evaluation.get("direction") == "exit"


def latest_visible(bars: list[dict[str, Any]], as_of: datetime) -> dict[str, Any]:
    visible = bars_as_of(bars, as_of)
    return visible[-1] if visible else {}


def bar_time(bar: dict[str, Any]) -> datetime | None:
    return parse_time(bar.get("observed_at"))


def bar_price(bar: dict[str, Any]) -> Decimal | None:
    return parse_decimal(bar.get("price_usd"))


def bar_liquidity(bar: dict[str, Any]) -> Decimal | None:
    return parse_decimal(bar.get("liquidity_usd"))


def bar_volume(bar: dict[str, Any]) -> Decimal | None:
    return parse_decimal(bar.get("volume_60m_usd"))


def smart_money_at(
    *,
    qualified: bool,
    purchase_observed: bool,
    purchased_at: datetime | None,
    as_of: datetime,
    mcie_verdict: str | None,
    market_data_reliable: bool,
    liquidity_usd: Decimal | None,
    price_usd: Decimal | None,
    entry_price_usd: Decimal | None,
) -> dict[str, Any]:
    return evaluate_smart_money_entry(
        qualified=qualified,
        purchase_observed=purchase_observed,
        purchased_at=purchased_at,
        mcie_verdict=mcie_verdict,
        market_data_reliable=market_data_reliable,
        liquidity_usd=liquidity_usd,
        price_usd=price_usd,
        entry_price_usd=entry_price_usd,
        now=as_of,
    )
