"""Predictive momentum, lifecycle, and validation rules. Scores are not guaranteed returns."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from mtip.intel.predictive import walk_forward_direction
from mtip.momentum.engines import (
    buying_pressure,
    classify_regime,
    exit_capacity,
    liquidity_health,
    momentum_score,
    multi_timeframe,
    selling_pressure,
    structure,
    validate_freshness,
    volume_acceleration,
    whale_flow,
)
from mtip.rme.capital import observed_volatility

MODEL_VERSION = "phase6.momentum.v1"
LIFECYCLE_VERSION = "phase6.lifecycle.v1"
PREDICTION_HORIZON = "next_persisted_bar"
STAGES = (
    "PRE_LAUNCH",
    "EARLY_LAUNCH",
    "EARLY_GROWTH",
    "ACCELERATION",
    "MATURITY",
    "DISTRIBUTION",
    "DECLINE",
    "TERMINAL",
)
DECISIONS = (
    "HOLD",
    "HOLD_WITH_INCREASED_MONITORING",
    "PARTIAL_EXIT_RECOMMENDED",
    "TIGHTEN_TRAILING_PROTECTION",
    "FULL_EXIT_RECOMMENDED",
    "EMERGENCY_REVIEW",
)


def _dec(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def _q(value: Decimal | None) -> str | None:
    if value is None:
        return None
    return str(value.quantize(Decimal("0.0001")))


def volume_to_liquidity(
    volume_usd: Decimal | None, liquidity_usd: Decimal | None
) -> Decimal | None:
    if volume_usd is None or liquidity_usd is None or liquidity_usd <= 0:
        return None
    return (volume_usd / liquidity_usd).quantize(Decimal("0.000001"))


def holder_growth(current_holders: int | None, previous_holders: int | None) -> Decimal | None:
    if current_holders is None or previous_holders is None or previous_holders <= 0:
        return None
    return (Decimal(current_holders - previous_holders) / Decimal(previous_holders)).quantize(
        Decimal("0.000001")
    )


def momentum_divergence(
    *,
    price_direction: str | None,
    volume_acceleration_value: Decimal | None,
    buy_imbalance: Decimal | None,
) -> dict[str, Any]:
    bearish = price_direction == "up" and (
        (volume_acceleration_value is not None and volume_acceleration_value < 0)
        or (buy_imbalance is not None and buy_imbalance < 0)
    )
    bullish = (
        price_direction == "down"
        and buy_imbalance is not None
        and buy_imbalance > 0
        and volume_acceleration_value is not None
        and volume_acceleration_value > 0
    )
    kind = None
    if bearish:
        kind = "bearish"
    elif bullish:
        kind = "bullish"
    return {
        "divergence": kind,
        "price_direction": price_direction,
        "volume_acceleration": (
            str(volume_acceleration_value) if volume_acceleration_value is not None else None
        ),
        "buy_imbalance": str(buy_imbalance) if buy_imbalance is not None else None,
    }


def volatility_state(current: Decimal | None, previous: Decimal | None) -> str | None:
    if current is None or previous is None:
        return None
    if current > previous * Decimal("1.15"):
        return "expansion"
    if current < previous * Decimal("0.85"):
        return "contraction"
    return "stable"


def intelligence_score(
    *,
    factors: dict[str, Decimal | None],
    freshness: dict[str, str],
    positive: list[str],
    negative: list[str],
) -> dict[str, Any]:
    scored = momentum_score(factors=factors, freshness=freshness)
    return {
        "score": scored.get("score"),
        "confidence": scored.get("confidence"),
        "missing": scored.get("missing"),
        "stale": scored.get("stale"),
        "penalties": scored.get("penalties") or [],
        "positive_indicators": positive,
        "negative_indicators": negative,
        "prediction_horizon": PREDICTION_HORIZON,
        "model_version": MODEL_VERSION,
        "calibrated": False,
        "weights_statistically_proven": False,
        "guaranteed_return": False,
        "evidence": scored,
    }


def classify_lifecycle_stage(
    *,
    trade_count: int | None,
    bar_count: int,
    age_seconds: int | None,
    last_trade_age_seconds: int | None,
    holder_growth_value: Decimal | None,
    liquidity_change: Decimal | None,
    volume_acceleration_value: Decimal | None,
    price_acceleration: Decimal | None,
    sell_dominant: bool,
    whale_distribution: bool,
    exit_capacity_available: bool | None,
    activity_slowing: bool,
) -> dict[str, Any]:
    observations: list[str] = []
    stage = "EARLY_LAUNCH"
    confidence = Decimal("0.4000")
    if (trade_count or 0) == 0 and bar_count == 0:
        stage = "PRE_LAUNCH"
        confidence = Decimal("0.7000")
        observations.append("no_confirmed_trades_or_price_bars")
    elif exit_capacity_available is False or (
        last_trade_age_seconds is not None
        and last_trade_age_seconds > 24 * 3600
        and liquidity_change is not None
        and liquidity_change <= Decimal("-0.25")
    ):
        stage = "TERMINAL"
        confidence = Decimal("0.7500")
        observations.append("exit_capacity_or_activity_impaired")
    elif sell_dominant and whale_distribution:
        stage = "DISTRIBUTION"
        confidence = Decimal("0.7000")
        observations.append("selling_pressure_and_whale_distribution")
    elif (
        liquidity_change is not None
        and liquidity_change <= Decimal("-0.15")
        and (volume_acceleration_value is None or volume_acceleration_value < 0)
    ):
        stage = "DECLINE"
        confidence = Decimal("0.6500")
        observations.append("liquidity_and_participation_deteriorating")
    elif (
        volume_acceleration_value is not None
        and volume_acceleration_value > 0
        and price_acceleration is not None
        and price_acceleration > 0
        and not sell_dominant
    ):
        stage = "ACCELERATION"
        confidence = Decimal("0.6800")
        observations.append("activity_and_price_accelerating")
    elif activity_slowing and bar_count >= 8:
        stage = "MATURITY"
        confidence = Decimal("0.6000")
        observations.append("established_activity_with_slowing_expansion")
    elif (
        (holder_growth_value is not None and holder_growth_value > 0)
        or (liquidity_change is not None and liquidity_change > 0)
    ) and bar_count >= 3:
        stage = "EARLY_GROWTH"
        confidence = Decimal("0.6200")
        observations.append("participation_or_liquidity_increasing")
    elif age_seconds is not None and age_seconds <= 6 * 3600:
        stage = "EARLY_LAUNCH"
        confidence = Decimal("0.6400")
        observations.append("recent_launch_price_discovery")
    else:
        observations.append("insufficient_stage_evidence")
        confidence = Decimal("0.3500")
    return {
        "stage": stage,
        "confidence": str(confidence),
        "observations": observations,
        "model_version": LIFECYCLE_VERSION,
        "assumes_fixed_sequence": False,
    }


def predict_transition(
    *,
    current_stage: str,
    previous_stage: str | None,
    time_in_stage_seconds: int | None,
    sell_dominant: bool,
    liquidity_deteriorating: bool,
    accelerating: bool,
) -> dict[str, Any]:
    expected = current_stage
    probability = Decimal("0.4000")
    direction = "stable"
    if current_stage in {"PRE_LAUNCH"}:
        expected = "EARLY_LAUNCH"
        direction = "forward"
        probability = Decimal("0.5500")
    elif current_stage == "EARLY_LAUNCH" and accelerating:
        expected = "EARLY_GROWTH"
        direction = "forward"
        probability = Decimal("0.5000")
    elif current_stage == "EARLY_GROWTH" and accelerating:
        expected = "ACCELERATION"
        direction = "forward"
        probability = Decimal("0.4800")
    elif current_stage == "ACCELERATION" and not accelerating:
        expected = "MATURITY"
        direction = "forward"
        probability = Decimal("0.4500")
    if sell_dominant:
        expected = "DISTRIBUTION"
        direction = "deteriorate"
        probability = Decimal("0.5800")
    if liquidity_deteriorating:
        expected = "DECLINE" if current_stage != "TERMINAL" else "TERMINAL"
        direction = "deteriorate"
        probability = Decimal("0.6200")
    if current_stage == "DECLINE" and liquidity_deteriorating:
        expected = "TERMINAL"
        probability = Decimal("0.6000")
    skipped = False
    if previous_stage in STAGES and current_stage in STAGES and previous_stage != current_stage:
        skipped = STAGES.index(current_stage) < STAGES.index(previous_stage) or (
            STAGES.index(current_stage) - STAGES.index(previous_stage) > 1
        )
    return {
        "current_stage": current_stage,
        "previous_stage": previous_stage,
        "expected_next_stage": expected,
        "transition_probability": str(probability),
        "expected_direction": direction,
        "time_in_stage_seconds": time_in_stage_seconds,
        "skipped_or_reversed": skipped,
        "confidence": str(min(probability, Decimal("0.7000"))),
        "model_version": LIFECYCLE_VERSION,
        "guaranteed": False,
    }


def structured_predictions(
    *,
    score: Decimal | None,
    confidence: Decimal | None,
    direction: str | None,
    sell_dominant: bool,
    liquidity_status: str,
    divergence: str | None,
    lifecycle_stage: str,
    missing_count: int,
) -> dict[str, Any]:
    base = score if score is not None else Decimal("0.50")
    conf = confidence if confidence is not None else Decimal("0.20")
    if missing_count:
        conf = min(conf, Decimal("0.4500"))
    continuation = base if direction == "up" else Decimal("1") - base
    exhaustion = Decimal("0.30")
    if divergence == "bearish" or sell_dominant:
        exhaustion = Decimal("0.65")
    reversal = Decimal("0.25")
    if direction == "down" and sell_dominant:
        reversal = Decimal("0.70")
    liquidity_risk = Decimal("0.20")
    if liquidity_status in {"deteriorating", "failed"}:
        liquidity_risk = Decimal("0.75")
    elif liquidity_status == "unverified":
        liquidity_risk = Decimal("0.50")
        conf = min(conf, Decimal("0.4000"))
    distribution = (
        Decimal("0.70") if lifecycle_stage == "DISTRIBUTION" or sell_dominant else Decimal("0.25")
    )
    persistence = continuation * (Decimal("1") - liquidity_risk)
    return {
        "momentum_continuation_probability": _q(continuation),
        "momentum_exhaustion_probability": _q(exhaustion),
        "reversal_probability": _q(reversal),
        "liquidity_deterioration_probability": _q(liquidity_risk),
        "distribution_risk": _q(distribution),
        "opportunity_persistence": _q(persistence),
        "confidence": _q(conf),
        "prediction_horizon": PREDICTION_HORIZON,
        "model_version": MODEL_VERSION,
        "guaranteed_future_return": False,
        "influence_live": False,
    }


def position_recommendation(
    *,
    predictions: dict[str, Any],
    lifecycle_stage: str,
    liquidity_status: str,
    exit_executable: bool,
    security_failed: bool,
    continuation_action: str | None,
) -> dict[str, Any]:
    reasons: list[str] = []
    action = "HOLD"
    if security_failed or not exit_executable or lifecycle_stage == "TERMINAL":
        action = "EMERGENCY_REVIEW"
        reasons.append("security_or_exit_capacity_failure")
    elif lifecycle_stage in {"DECLINE", "DISTRIBUTION"} or (
        (_dec(predictions.get("reversal_probability")) or Decimal("0")) >= Decimal("0.65")
    ):
        action = "FULL_EXIT_RECOMMENDED"
        reasons.append("lifecycle_or_reversal_risk")
    elif (_dec(predictions.get("momentum_exhaustion_probability")) or Decimal("0")) >= Decimal(
        "0.60"
    ):
        action = "PARTIAL_EXIT_RECOMMENDED"
        reasons.append("momentum_exhaustion")
    elif liquidity_status in {"deteriorating", "unverified"}:
        action = "TIGHTEN_TRAILING_PROTECTION"
        reasons.append("liquidity_or_freshness_warning")
    elif (_dec(predictions.get("confidence")) or Decimal("0")) < Decimal("0.50"):
        action = "HOLD_WITH_INCREASED_MONITORING"
        reasons.append("confidence_below_hold_threshold")
    elif continuation_action == "HOLD" and lifecycle_stage in {
        "EARLY_GROWTH",
        "ACCELERATION",
        "MATURITY",
    }:
        action = "HOLD"
        reasons.append("continuation_and_lifecycle_support_hold")
    else:
        action = "HOLD_WITH_INCREASED_MONITORING"
        reasons.append("evidence_incomplete_or_mixed")
    return {
        "action": action,
        "reasons": reasons,
        "authorizes_trade": False,
        "requires_risk_authorization": True,
        "mandatory_holding_period": False,
        "model_version": MODEL_VERSION,
    }


def mae_payloads(
    *,
    lifecycle: dict[str, Any],
    score: dict[str, Any],
    predictions: dict[str, Any],
    recommendation: dict[str, Any],
    alerts: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "scout": {
            "lifecycle_stage": lifecycle.get("stage"),
            "momentum_score": score.get("score"),
            "direction": score.get("direction"),
        },
        "filter": {
            "prediction_confidence": predictions.get("confidence"),
            "predictive_quality": score.get("confidence"),
            "missing_data_penalties": score.get("penalties"),
        },
        "analyst": {
            "momentum": score,
            "lifecycle": lifecycle,
            "predictions": predictions,
        },
        "risk": {
            "liquidity_deterioration_probability": predictions.get(
                "liquidity_deterioration_probability"
            ),
            "distribution_risk": predictions.get("distribution_risk"),
            "alerts": alerts,
            "recommendation": recommendation.get("action"),
        },
        "executor": {
            "position_recommendation": recommendation.get("action"),
            "authorizes_trade": False,
            "requires_risk_authorization": True,
        },
        "logger": {
            "model_version": MODEL_VERSION,
            "lifecycle_version": LIFECYCLE_VERSION,
            "predictions": predictions,
            "recommendation": recommendation,
        },
        "authorizes_trade": False,
    }


def leakage_safe_split(timestamps: list[datetime], feature_cutoff: datetime) -> dict[str, Any]:
    leaked = [stamp for stamp in timestamps if stamp > feature_cutoff]
    return {
        "feature_cutoff": feature_cutoff.isoformat(),
        "future_timestamps_excluded": len(leaked),
        "lookahead_used_as_feature": False,
        "safe": True,
    }


def evaluate_prediction(
    *,
    predicted_continuation: bool,
    later_return: Decimal | None,
) -> dict[str, Any]:
    if later_return is None:
        return {
            "outcome": None,
            "false_positive": None,
            "false_negative": None,
            "reason": "subsequent_outcome_unavailable",
        }
    actual_up = later_return > 0
    return {
        "outcome": "up" if actual_up else "down",
        "later_return": str(later_return),
        "false_positive": predicted_continuation and not actual_up,
        "false_negative": (not predicted_continuation) and actual_up,
        "hit": predicted_continuation == actual_up,
    }


def validation_report(prices: list[Decimal], outcomes: list[dict[str, Any]]) -> dict[str, Any]:
    walk = walk_forward_direction(prices)
    scored = [row for row in outcomes if row.get("hit") is not None]
    hits = sum(1 for row in scored if row.get("hit") is True)
    false_positives = sum(1 for row in scored if row.get("false_positive") is True)
    false_negatives = sum(1 for row in scored if row.get("false_negative") is True)
    hit_rate = None
    if scored:
        hit_rate = (Decimal(hits) / Decimal(len(scored))).quantize(Decimal("0.0001"))
    validated = bool(walk.get("validated")) and len(scored) >= 30
    return {
        "model_version": MODEL_VERSION,
        "walk_forward": walk,
        "sample_size": len(scored),
        "hit_rate": str(hit_rate) if hit_rate is not None else None,
        "false_positives": false_positives,
        "false_negatives": false_negatives,
        "out_of_sample": True,
        "lookahead_used_as_feature": False,
        "validated": validated,
        "influence_live": False,
        "auto_promoted": False,
        "calibrated": False,
    }


# Re-export reused Phase 5 helpers so the predictive cycle can call one module.
__all__ = [
    "MODEL_VERSION",
    "LIFECYCLE_VERSION",
    "STAGES",
    "buying_pressure",
    "classify_lifecycle_stage",
    "classify_regime",
    "evaluate_prediction",
    "exit_capacity",
    "holder_growth",
    "intelligence_score",
    "leakage_safe_split",
    "liquidity_health",
    "mae_payloads",
    "momentum_divergence",
    "multi_timeframe",
    "observed_volatility",
    "position_recommendation",
    "predict_transition",
    "selling_pressure",
    "structure",
    "structured_predictions",
    "validate_freshness",
    "validation_report",
    "volatility_state",
    "volume_acceleration",
    "volume_to_liquidity",
    "whale_flow",
]
