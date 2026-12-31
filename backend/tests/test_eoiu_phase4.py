"""EOIU Phase 4 walk-forward momentum, lifecycle, and wallet reliability."""

from __future__ import annotations

from decimal import Decimal

from mtip.intel.predictive import classify_lifecycle, walk_forward_direction, wallet_reliability


def test_walk_forward_refuses_short_series_and_never_influences_live() -> None:
    short = walk_forward_direction([Decimal("1"), Decimal("1.1"), Decimal("1.2")])
    assert short["validated"] is False
    assert short["influence_live"] is False
    prices = [Decimal("1")]
    for index in range(40):
        prices.append(prices[-1] * (Decimal("1.02") if index % 2 == 0 else Decimal("0.99")))
    result = walk_forward_direction(prices)
    assert result["influence_live"] is False
    assert result["sample_size"] >= 10
    assert result["oos_hit_rate"] is not None
    assert result["baseline_hit_rate"] is not None
    assert result.get("probability") is None
    assert result.get("calibrated") is False


def test_lifecycle_launch_and_unknown_without_bars() -> None:
    launch = classify_lifecycle(age_seconds=600, bars=[], whale_events=[])
    assert launch["stage"] == "launch"
    unknown = classify_lifecycle(age_seconds=90_000, bars=[], whale_events=[])
    assert unknown["stage"] == "unknown"


def test_wallet_reliability_fail_closed_and_deterioration() -> None:
    incomplete = wallet_reliability(
        complete=False,
        win_rate_90d=Decimal("0.80"),
        win_rate_30d=Decimal("0.80"),
        consistency=Decimal("0.70"),
        sharpe=Decimal("1.2"),
        early_entry=Decimal("0.60"),
        exit_efficiency=Decimal("1.10"),
        profitable=True,
    )
    assert incomplete["score"] is None
    deteriorated = wallet_reliability(
        complete=True,
        win_rate_90d=Decimal("0.70"),
        win_rate_30d=Decimal("0.50"),
        consistency=Decimal("0.60"),
        sharpe=Decimal("0.8"),
        early_entry=Decimal("0.55"),
        exit_efficiency=Decimal("1.05"),
        profitable=True,
    )
    assert deteriorated["deterioration"] is True
    assert deteriorated["score"] is not None
