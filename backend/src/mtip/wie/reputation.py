"""Wallet reputation scoring and behavioral fingerprints from observed history."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from mtip.wie.types import claim_identity, evidence_payload


def _as_decimal(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def score_reputation(
    *,
    classifications: list[str] | None = None,
    data_complete: bool = False,
    profitable: bool = False,
    includes_unrealized_only: bool = False,
    realized_pnl_usd: object = None,
    trade_count: int | None = None,
    win_rate: object = None,
) -> dict[str, Any]:
    """Score 0-100 from realized HTIS metrics. Unrealized-only profit never helps."""
    labels = [str(item) for item in (classifications or [])]
    score = Decimal("50")
    reasons: list[str] = []
    if data_complete:
        score += Decimal("5")
        reasons.append("history_complete")
    else:
        score -= Decimal("10")
        reasons.append("history_incomplete")
    realized = _as_decimal(realized_pnl_usd)
    realized_profit = (
        profitable and not includes_unrealized_only and realized is not None and realized > 0
    )
    if realized_profit:
        score += Decimal("15")
        reasons.append("realized_profit")
    elif includes_unrealized_only:
        reasons.append("unrealized_only_ignored")
    if "smart_money" in labels and realized_profit:
        score += Decimal("10")
        reasons.append("smart_money")
    if "consistently_profitable" in labels and realized_profit:
        score += Decimal("8")
        reasons.append("consistently_profitable")
    if "high_risk" in labels:
        score -= Decimal("20")
        reasons.append("high_risk")
    if "insider_associated" in labels:
        score -= Decimal("5")
        reasons.append("insider_associated_behavior")
    if "sniper" in labels:
        reasons.append("sniper_behavior")
    if isinstance(trade_count, int) and trade_count > 0:
        score += Decimal(min(trade_count, 10))
        reasons.append("observed_trades")
    rate = _as_decimal(win_rate)
    if rate is not None and realized_profit:
        score += (rate * Decimal("10")).quantize(Decimal("0.01"))
        reasons.append("realized_win_rate")
    if score < 0:
        score = Decimal("0")
    if score > 100:
        score = Decimal("100")
    return {
        "score": str(score.quantize(Decimal("0.01"))),
        "reasons": reasons,
        "realized_profit_used": realized_profit,
        "includes_unrealized_only": includes_unrealized_only,
        "identity": claim_identity(),
        "evidence": evidence_payload(
            method="htis_realized_metrics",
            classifications=labels,
            data_complete=data_complete,
        ),
    }


def build_fingerprint(
    *,
    classifications: list[str] | None = None,
    launch_count: int = 0,
    unique_tokens: int = 0,
    early_buy_count: int = 0,
    funding_in_count: int = 0,
    funding_out_count: int = 0,
    co_trade_partners: int = 0,
    trade_count: int | None = None,
    data_complete: bool = False,
    median_hold_seconds: object = None,
) -> dict[str, Any]:
    labels = [str(item) for item in (classifications or [])]
    return {
        "classifications": labels,
        "launch_count": launch_count,
        "unique_tokens": unique_tokens,
        "early_buy_count": early_buy_count,
        "funding_in_count": funding_in_count,
        "funding_out_count": funding_out_count,
        "co_trade_partners": co_trade_partners,
        "trade_count": trade_count,
        "data_complete": data_complete,
        "median_hold_seconds": str(median_hold_seconds)
        if median_hold_seconds is not None
        else None,
        "identity_attribution": False,
        "identity": claim_identity(),
        "evidence": evidence_payload(method="observed_activity_fingerprint"),
    }
