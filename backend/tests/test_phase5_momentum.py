"""Phase 5 momentum continuation, pressure, liquidity, and re-entry rules."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from mtip.momentum.engines import (
    apply_continuation_overlay,
    buying_pressure,
    calibrate_from_reviews,
    classify_momentum,
    copy_momentum_divergence,
    exit_capacity,
    holding_decision,
    liquidity_health,
    momentum_score,
    monotonic_trail,
    multi_timeframe,
    outcome_review,
    reentry_allowed,
    selling_pressure,
    shadow_compare,
    structure,
    timeframe_support,
    validate_freshness,
    volume_acceleration,
    whale_flow,
)


def _times(count: int, step: int) -> list[datetime]:
    start = datetime(2026, 12, 31, 12, 0, tzinfo=UTC)
    return [start + timedelta(seconds=step * index) for index in range(count)]


def test_unsupported_intervals_are_not_invented() -> None:
    coarse = timeframe_support(resolution_seconds=60, requested_seconds=15)
    assert coarse["supported"] is False
    frames = multi_timeframe(
        timestamps=_times(6, 60),
        prices=[
            Decimal("1"),
            Decimal("1.01"),
            Decimal("1.03"),
            Decimal("1.04"),
            Decimal("1.06"),
            Decimal("1.08"),
        ],
        volumes=[
            Decimal("10"),
            Decimal("11"),
            Decimal("12"),
            Decimal("14"),
            Decimal("15"),
            Decimal("18"),
        ],
    )
    assert 15 not in frames["supported_intervals"]
    assert 60 in frames["supported_intervals"]
    assert frames["single_candle_decision"] is False
    supported = [row for row in frames["frames"] if row["interval_seconds"] == 60][0]
    assert supported["bars"] is not None
    stale = validate_freshness(
        observed_at=datetime(2026, 12, 31, 11, 0, tzinfo=UTC),
        now=datetime(2026, 12, 31, 12, 0, tzinfo=UTC),
        max_age_seconds=120,
    )
    assert stale["state"] == "stale"
    assert stale["fresh"] is False


def test_buying_and_selling_pressure_and_structure() -> None:
    pressure = buying_pressure(
        [
            {"side": "buy", "wallet": "a", "volume": "10", "large": True},
            {"side": "buy", "wallet": "b", "volume": "8"},
            {"side": "sell", "wallet": "c", "volume": "3"},
        ],
        liquidity_usd=Decimal("1000"),
    )
    assert pressure["buy_count"] == 2
    assert pressure["sell_count"] == 1
    assert pressure["organic"] is True
    sells = selling_pressure(pressure)
    assert sells["sell_dominant"] is False
    accel = volume_acceleration([Decimal("10"), Decimal("12"), Decimal("18")])
    assert accel is not None
    shaped = structure(
        [Decimal("1"), Decimal("1.1"), Decimal("1.05"), Decimal("1.2"), Decimal("1.3")]
    )
    assert shaped["higher_high"] is True
    coordinated = buying_pressure(
        [{"side": "buy", "wallet": "a", "volume": "4"} for _ in range(6)],
        liquidity_usd=Decimal("1000"),
    )
    assert coordinated["organic"] is False
    assert coordinated["coordinated_suspected"] is True


def test_whale_cluster_and_exit_capacity() -> None:
    whale = whale_flow(
        accumulation_events=3,
        distribution_events=0,
        cluster_linked=True,
        creator_selling=False,
        independent_buyers=1,
    )
    assert whale["independent_accumulation"] is False
    missing = exit_capacity(
        position_quantity=Decimal("10"),
        executable_proceeds_usd=None,
        max_slippage_bps=150,
        liquidity_usd=Decimal("50000"),
        quote_fresh=False,
    )
    assert missing["sellable_quantity"] is None
    assert missing["displayed_price_used"] is False
    capacity = exit_capacity(
        position_quantity=Decimal("10"),
        executable_proceeds_usd=Decimal("100"),
        max_slippage_bps=150,
        liquidity_usd=Decimal("50000"),
        quote_fresh=True,
    )
    assert capacity["sellable_quantity"] is not None
    health = liquidity_health(
        liquidity_usd=Decimal("8000"),
        previous_liquidity_usd=Decimal("10000"),
        reserve_change=None,
        quote_fresh=True,
    )
    assert health["status"] == "deteriorating"


def test_missing_data_reduces_confidence_and_states_map_to_actions() -> None:
    thin = momentum_score(
        factors={"price_acceleration": Decimal("0.8")},
        freshness={"price_acceleration": "unverified"},
    )
    full = momentum_score(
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
    )
    assert thin["confidence"] is not None and full["confidence"] is not None
    assert Decimal(thin["confidence"]) < Decimal(full["confidence"])
    stale = momentum_score(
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
        freshness={"price_acceleration": "stale"},
    )
    assert stale["confidence"] is not None
    assert Decimal(stale["confidence"]) <= Decimal("0.3500")
    strong = classify_momentum(
        score=Decimal("0.80"),
        direction="up",
        pressure={"buy_count": 8, "sell_count": 2, "organic": True, "imbalance": "0.40"},
        whale={"distribution_events": 0},
        liquidity_status="healthy",
        adversarial_high_risk=False,
        security_failed=False,
        exit_executable=True,
        structure_state={"higher_high": True, "rejected_high": False},
    )
    assert strong["action"] == "HOLD"
    reversal = classify_momentum(
        score=Decimal("0.20"),
        direction="down",
        pressure={"buy_count": 1, "sell_count": 6, "organic": True, "imbalance": "-0.40"},
        whale={"distribution_events": 2},
        liquidity_status="deteriorating",
        adversarial_high_risk=False,
        security_failed=False,
        exit_executable=True,
        structure_state={"higher_high": False, "rejected_high": True},
    )
    assert reversal["action"] == "FULL_EXIT"
    critical = classify_momentum(
        score=Decimal("0.90"),
        direction="up",
        pressure={"buy_count": 8, "sell_count": 1, "organic": True},
        whale={"distribution_events": 0},
        liquidity_status="healthy",
        adversarial_high_risk=False,
        security_failed=True,
        exit_executable=False,
        structure_state={"higher_high": True},
    )
    assert critical["action"] == "EMERGENCY_REVIEW"
    rising_illiquid = classify_momentum(
        score=Decimal("0.80"),
        direction="up",
        pressure={"buy_count": 8, "sell_count": 2, "organic": True, "imbalance": "0.40"},
        whale={"distribution_events": 0},
        liquidity_status="unverified",
        adversarial_high_risk=False,
        security_failed=False,
        exit_executable=True,
        structure_state={"higher_high": True, "rejected_high": False},
    )
    assert rising_illiquid["classification"] != "STRONG_BULLISH_CONTINUATION"


def test_holding_is_not_tied_to_twenty_minutes() -> None:
    held = holding_decision(
        classification="STRONG_BULLISH_CONTINUATION",
        action="HOLD",
        hold_seconds=1500,
        net_return=Decimal("0.22"),
        strategy_expiry_seconds=None,
        max_monitor_seconds=3600,
    )
    assert held["action"] == "HOLD"
    assert held["held_beyond_twenty_minutes"] is True
    assert held["mandatory_twenty_minute_hold"] is False
    early = holding_decision(
        classification="BEARISH_REVERSAL",
        action="FULL_EXIT",
        hold_seconds=45,
        net_return=Decimal("0.04"),
        strategy_expiry_seconds=None,
        max_monitor_seconds=3600,
    )
    assert early["action"] == "FULL_EXIT"
    profitable_weak = holding_decision(
        classification="MOMENTUM_EXHAUSTION",
        action="HOLD",
        hold_seconds=400,
        net_return=Decimal("0.18"),
        strategy_expiry_seconds=None,
        max_monitor_seconds=3600,
    )
    assert profitable_weak["action"] == "PARTIAL_EXIT"


def test_trailing_reentry_copy_and_outcomes() -> None:
    assert monotonic_trail(Decimal("0.10"), Decimal("0.14")) == Decimal("0.10")
    overlay = apply_continuation_overlay(
        profit_action="HOLD",
        profit_reason="no_exit_condition",
        continuation_action="FULL_EXIT",
        continuation_classification="BEARISH_REVERSAL",
        quote_executable=True,
        security_failed=False,
    )
    assert overlay["action"] == "FULL_EXIT"
    blocked = reentry_allowed(
        fresh_quote=True,
        liquidity_ok=True,
        momentum_ok=True,
        security_pass=True,
        risk_authorized=False,
        duplicate_event=True,
        prior_profit_only=True,
    )
    assert blocked["allowed"] is False
    assert "duplicate_reentry_prevented" in blocked["reasons"]
    fresh = reentry_allowed(
        fresh_quote=True,
        liquidity_ok=True,
        momentum_ok=True,
        security_pass=True,
        risk_authorized=True,
        duplicate_event=False,
        prior_profit_only=False,
        wallet_reassessed=True,
    )
    assert fresh["allowed"] is True
    prior_only = reentry_allowed(
        fresh_quote=True,
        liquidity_ok=True,
        momentum_ok=False,
        security_pass=True,
        risk_authorized=True,
        duplicate_event=False,
        prior_profit_only=True,
    )
    assert prior_only["allowed"] is False
    divergence = copy_momentum_divergence(
        source_exited=True,
        mt_action="HOLD",
        source_momentum="BEARISH_REVERSAL",
        mt_momentum="STRONG_BULLISH_CONTINUATION",
    )
    assert divergence["diverged"] is True
    early_close = copy_momentum_divergence(
        source_exited=False,
        mt_action="FULL_EXIT",
        source_momentum="STRONG_BULLISH_CONTINUATION",
        mt_momentum="BEARISH_REVERSAL",
    )
    assert early_close["reason"] == "mtip_closed_before_source_wallet"
    review = outcome_review(
        decision="HOLD",
        later_return=Decimal("-0.08"),
        mfe=Decimal("0.04"),
        mae=Decimal("-0.08"),
    )
    assert review["delayed_exit"] is True
    assert review["auto_live_parameter_change"] is False
    shadow = shadow_compare(
        continuation_decision="HOLD",
        baseline_decision="FULL_EXIT",
        later_return=Decimal("0.06"),
    )
    assert shadow["live_parameters_changed"] is False
    calibration = calibrate_from_reviews(
        [{"decision": "HOLD", "later_return": "0.04"} for _ in range(4)]
    )
    assert calibration["auto_live_parameter_change"] is False
    assert calibration["calibrated"] is False
