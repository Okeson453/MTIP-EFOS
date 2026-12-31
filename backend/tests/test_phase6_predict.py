"""Phase 6 predictive momentum, lifecycle, validation, and fail-closed rules."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from mtip.predict.engines import (
    classify_lifecycle_stage,
    evaluate_prediction,
    intelligence_score,
    leakage_safe_split,
    mae_payloads,
    momentum_divergence,
    position_recommendation,
    predict_transition,
    structured_predictions,
    validation_report,
    volume_to_liquidity,
)


def test_missing_data_reduces_intelligence_confidence() -> None:
    thin = intelligence_score(
        factors={"price_acceleration": Decimal("0.8")},
        freshness={"price_acceleration": "unverified"},
        positive=["price_direction_up"],
        negative=[],
    )
    full = intelligence_score(
        factors={
            "price_acceleration": Decimal("0.8"),
            "volume_acceleration": Decimal("0.7"),
            "imbalance": Decimal("0.7"),
            "structure": Decimal("0.8"),
            "liquidity": Decimal("0.8"),
            "whale": Decimal("0.7"),
            "wallet_quality": Decimal("0.6"),
            "lifecycle": Decimal("0.6"),
            "adversarial": Decimal("1"),
            "regime": Decimal("0.7"),
        },
        freshness={},
        positive=["organic_buying_pressure"],
        negative=[],
    )
    assert thin["confidence"] is not None and full["confidence"] is not None
    assert Decimal(thin["confidence"]) < Decimal(full["confidence"])
    assert thin["guaranteed_return"] is False
    assert thin["model_version"] == "phase6.momentum.v1"
    assert volume_to_liquidity(Decimal("200"), Decimal("1000")) == Decimal("0.200000")
    assert volume_to_liquidity(None, Decimal("1000")) is None


def test_lifecycle_stages_are_evidence_based() -> None:
    pre = classify_lifecycle_stage(
        trade_count=0,
        bar_count=0,
        age_seconds=10,
        last_trade_age_seconds=None,
        holder_growth_value=None,
        liquidity_change=None,
        volume_acceleration_value=None,
        price_acceleration=None,
        sell_dominant=False,
        whale_distribution=False,
        exit_capacity_available=None,
        activity_slowing=False,
    )
    assert pre["stage"] == "PRE_LAUNCH"
    terminal = classify_lifecycle_stage(
        trade_count=4,
        bar_count=6,
        age_seconds=90000,
        last_trade_age_seconds=90000,
        holder_growth_value=None,
        liquidity_change=Decimal("-0.40"),
        volume_acceleration_value=Decimal("-0.2"),
        price_acceleration=Decimal("-0.1"),
        sell_dominant=True,
        whale_distribution=True,
        exit_capacity_available=False,
        activity_slowing=True,
    )
    assert terminal["stage"] == "TERMINAL"
    acceleration = classify_lifecycle_stage(
        trade_count=20,
        bar_count=8,
        age_seconds=4000,
        last_trade_age_seconds=20,
        holder_growth_value=Decimal("0.10"),
        liquidity_change=Decimal("0.05"),
        volume_acceleration_value=Decimal("0.20"),
        price_acceleration=Decimal("0.04"),
        sell_dominant=False,
        whale_distribution=False,
        exit_capacity_available=True,
        activity_slowing=False,
    )
    assert acceleration["stage"] == "ACCELERATION"
    assert acceleration["assumes_fixed_sequence"] is False
    transition = predict_transition(
        current_stage="DISTRIBUTION",
        previous_stage="ACCELERATION",
        time_in_stage_seconds=120,
        sell_dominant=True,
        liquidity_deteriorating=False,
        accelerating=False,
    )
    assert transition["expected_next_stage"] == "DISTRIBUTION"
    assert transition["guaranteed"] is False
    assert transition["time_in_stage_seconds"] == 120


def test_predictions_and_position_recommendations_stay_fail_closed() -> None:
    predictions = structured_predictions(
        score=Decimal("0.40"),
        confidence=Decimal("0.30"),
        direction="down",
        sell_dominant=True,
        liquidity_status="deteriorating",
        divergence="bearish",
        lifecycle_stage="DISTRIBUTION",
        missing_count=3,
    )
    assert predictions["guaranteed_future_return"] is False
    assert predictions["influence_live"] is False
    rec = position_recommendation(
        predictions=predictions,
        lifecycle_stage="DISTRIBUTION",
        liquidity_status="deteriorating",
        exit_executable=True,
        security_failed=False,
        continuation_action="PARTIAL_EXIT",
    )
    assert rec["action"] == "FULL_EXIT_RECOMMENDED"
    assert rec["authorizes_trade"] is False
    assert rec["requires_risk_authorization"] is True
    emergency = position_recommendation(
        predictions=predictions,
        lifecycle_stage="TERMINAL",
        liquidity_status="failed",
        exit_executable=False,
        security_failed=True,
        continuation_action="HOLD",
    )
    assert emergency["action"] == "EMERGENCY_REVIEW"
    hold = position_recommendation(
        predictions={
            **predictions,
            "reversal_probability": "0.20",
            "momentum_exhaustion_probability": "0.20",
            "confidence": "0.70",
        },
        lifecycle_stage="ACCELERATION",
        liquidity_status="healthy",
        exit_executable=True,
        security_failed=False,
        continuation_action="HOLD",
    )
    assert hold["action"] == "HOLD"
    assert hold["mandatory_holding_period"] is False


def test_mae_payloads_and_validation_do_not_leak_or_promote() -> None:
    mae = mae_payloads(
        lifecycle={"stage": "EARLY_GROWTH"},
        score={"score": "0.70", "confidence": "0.60", "direction": "up", "penalties": []},
        predictions={"confidence": "0.55", "liquidity_deterioration_probability": "0.20"},
        recommendation={"action": "HOLD"},
        alerts=[],
    )
    assert mae["scout"]["lifecycle_stage"] == "EARLY_GROWTH"
    assert mae["executor"]["authorizes_trade"] is False
    assert mae["executor"]["requires_risk_authorization"] is True
    leak = leakage_safe_split(
        [datetime(2026, 12, 31, 12, 0, tzinfo=UTC), datetime(2026, 12, 31, 13, 0, tzinfo=UTC)],
        datetime(2026, 12, 31, 12, 30, tzinfo=UTC),
    )
    assert leak["lookahead_used_as_feature"] is False
    outcome = evaluate_prediction(predicted_continuation=True, later_return=Decimal("-0.04"))
    assert outcome["false_positive"] is True
    miss = evaluate_prediction(predicted_continuation=False, later_return=Decimal("0.05"))
    assert miss["false_negative"] is True
    report = validation_report(
        [Decimal("1"), Decimal("1.1"), Decimal("1.05"), Decimal("1.2")],
        [outcome, miss],
    )
    assert report["influence_live"] is False
    assert report["auto_promoted"] is False
    divergence = momentum_divergence(
        price_direction="up",
        volume_acceleration_value=Decimal("-0.10"),
        buy_imbalance=Decimal("-0.20"),
    )
    assert divergence["divergence"] == "bearish"
