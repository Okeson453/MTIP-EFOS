"""Phase 2 specialist contracts, engines, isolation, and MAE routing."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from mtip.intel.contract import CONTRACT_VERSION, MAE_ROUTING, SPECIALISTS, specialist_output
from mtip.intel.engines import (
    adaptive_exit,
    adversarial_indicators,
    allocate_capital,
    classify_token_creation,
    classify_token_stage,
    classify_whale_activity,
    cluster_confidence,
    cross_chain_identity,
    early_momentum,
    execution_preflight,
    launch_discovery,
    narrative_signal,
    normalize_chain_opportunity,
    rank_opportunity,
    relationship_evidence,
    reliability_with_costs,
    social_manipulation,
    token_whale_threshold,
    tournament_shadow_result,
    wallet_window_metrics,
)
from mtip.mae.decision_checker import challenge_handoff
from mtip.mse.scoring import score_opportunity
from mtip.rme.exit_optimizer import optimize_exit


def test_versioned_contract_never_authorizes_trade() -> None:
    payload = specialist_output(
        component="LaunchHunter",
        token_id="tok",
        chain="solana",
        event_timestamp=datetime.now(UTC),
        result={"opportunity_status": "watch"},
        confidence="0.5000",
        data_freshness="fresh",
        evidence={"fabricated": False},
        warnings=[],
        recommended_next_action="handoff_scout",
        input_refs=["launch:1"],
    )
    assert payload["contract_version"] == CONTRACT_VERSION
    assert payload["authorizes_trade"] is False
    assert "scout" in payload["mae_consumers"]
    assert set(SPECIALISTS) == set(MAE_ROUTING["logger"])
    assert MAE_ROUTING["executor"] == ()


def test_launch_hunter_duplicate_and_early_metrics() -> None:
    created = classify_token_creation(launchpad="pump.fun", create_signature="sig", mint="mint")
    assert created["classification"] == "verified_create_event"
    duplicate = launch_discovery(
        age_seconds=30,
        liquidity_usd=Decimal("8000"),
        trade_count=12,
        buy_count=9,
        holder_count=20,
        top10_share=Decimal("0.30"),
        creator="creator",
        duplicate=True,
    )
    assert duplicate["opportunity_status"] == "duplicate"
    live = launch_discovery(
        age_seconds=30,
        liquidity_usd=Decimal("8000"),
        trade_count=12,
        buy_count=9,
        holder_count=20,
        top10_share=Decimal("0.30"),
        creator="creator",
        duplicate=False,
    )
    assert live["opportunity_status"] == "investigate"
    assert live["discovery_confidence"] is not None


def test_smart_money_shared_funding_is_not_ownership() -> None:
    verdict = relationship_evidence(
        shared_funding=True,
        co_holding=False,
        coordinated_trades=0,
        interaction_count=1,
    )
    assert verdict["common_ownership"] is False
    assert "shared_funding_is_not_common_ownership" in verdict["relationship_evidence"]
    cluster = cluster_confidence(
        member_count=4,
        evidence_types=["coordinated_trading", "token_co_holding"],
        wie_confidence="verified",
    )
    assert Decimal(cluster["cluster_confidence"]) > Decimal("0.50")
    assert cluster["identity_attribution"] is False


def test_whale_threshold_is_token_specific() -> None:
    thin = token_whale_threshold(liquidity_usd=Decimal("10000"), volume_60m_usd=Decimal("2000"))
    deep = token_whale_threshold(liquidity_usd=Decimal("500000"), volume_60m_usd=Decimal("80000"))
    assert thin is not None and deep is not None and thin < deep
    missing = classify_whale_activity(
        side="buy",
        size_usd=Decimal("1000"),
        threshold_usd=None,
        previous_position=None,
        current_position=None,
        liquidity_usd=None,
        tx_count_window=None,
    )
    assert missing["classification"] == "unverified"
    large = classify_whale_activity(
        side="buy",
        size_usd=Decimal("4000"),
        threshold_usd=thin,
        previous_position=Decimal("0.01"),
        current_position=Decimal("0.04"),
        liquidity_usd=Decimal("10000"),
        tx_count_window=9,
    )
    assert large["significant"] is True
    assert large["market_impact"] is not None


def test_narrative_and_social_do_not_fabricate_or_label_bots() -> None:
    narrative = narrative_signal(
        listing_recent=4,
        listing_prior=1,
        platforms=["twitter", "telegram"],
        engagement=None,
        source="dexscreener",
        observed_age_seconds=120,
    )
    assert narrative["engagement_available"] is False
    assert narrative["buying_demand_proven"] is False
    assert narrative["lifecycle"] == "emerging"
    social = social_manipulation(
        social_count=4,
        unique_urls=1,
        shared_url_tokens=3,
        burst_count=6,
        account_feed_available=False,
        engagement_concentration=None,
    )
    assert social["account_labeled_bot"] is False
    assert social["bot_classification"] == "unverified_no_account_feed"
    assert "repeated_content" in social["indicators"]


def test_early_momentum_and_lifecycle_use_verified_inputs() -> None:
    weak = early_momentum(
        prices=[Decimal("1")],
        volumes=[],
        buy_count=None,
        sell_count=None,
        liquidity_now=None,
        liquidity_prev=None,
        observed_age_seconds=None,
    )
    assert weak["momentum_score"] is None
    strong = early_momentum(
        prices=[Decimal("1.00"), Decimal("1.02"), Decimal("1.05"), Decimal("1.10")],
        volumes=[Decimal("10"), Decimal("12"), Decimal("18")],
        buy_count=12,
        sell_count=4,
        liquidity_now=Decimal("20000"),
        liquidity_prev=Decimal("18000"),
        observed_age_seconds=60,
    )
    assert strong["direction"] == "up"
    assert strong["influence_live"] is False
    stage = classify_token_stage(
        age_seconds=120,
        pump_lifecycle="bonding_curve",
        curve_progress=Decimal("0.20"),
        complete=False,
        pumpswap_verified=False,
        bars_sufficient=False,
        whale_events=[],
        last_trade_age_seconds=10,
        market_structure=None,
    )
    assert stage["stage"] == "early_bonding_curve"
    graduated = classify_token_stage(
        age_seconds=9000,
        pump_lifecycle="pumpswap",
        curve_progress=Decimal("1"),
        complete=True,
        pumpswap_verified=True,
        bars_sufficient=True,
        whale_events=[],
        last_trade_age_seconds=30,
        market_structure=None,
    )
    assert graduated["stage"] == "pumpswap_active"


def test_wallet_reliability_separates_pnl_and_requires_history() -> None:
    metrics = wallet_window_metrics(
        [
            {"pnl_usd": "10", "roi": "0.2", "hold_seconds": "30"},
            {"pnl_usd": "-4", "roi": "-0.1", "hold_seconds": "90"},
        ]
    )
    assert metrics["complete"] is True
    assert metrics["win_rate"] is not None
    incomplete = reliability_with_costs(
        complete=False,
        win_rate_90d=Decimal("0.8"),
        win_rate_30d=Decimal("0.7"),
        win_rate_7d=Decimal("0.6"),
        realized_pnl_usd=Decimal("100"),
        unrealized_pnl_usd=Decimal("50"),
        fees_usd=Decimal("2"),
        follower_delay_seconds=30,
        consistency=Decimal("0.6"),
    )
    assert incomplete["score"] is None
    scored = reliability_with_costs(
        complete=True,
        win_rate_90d=Decimal("0.70"),
        win_rate_30d=Decimal("0.65"),
        win_rate_7d=Decimal("0.60"),
        realized_pnl_usd=Decimal("100"),
        unrealized_pnl_usd=Decimal("40"),
        fees_usd=Decimal("5"),
        follower_delay_seconds=30,
        consistency=Decimal("0.60"),
    )
    assert scored["score"] is not None
    assert scored["unrealized_pnl_usd"] == "40"


def test_cross_chain_never_treats_identical_addresses_as_same_asset() -> None:
    identity = cross_chain_identity(
        left_chain="ethereum",
        left_address="0xabc",
        right_chain="base",
        right_address="0xabc",
        left_symbol="PEPE",
        right_symbol="PEPE",
    )
    assert identity["same_asset"] is False
    assert identity["identical_address_across_networks"] is True
    missing = normalize_chain_opportunity(
        chain="solana", liquidity_usd=None, volume_usd=Decimal("10"), activity=3
    )
    assert missing["normalized_score"] is None


def test_ranker_penalizes_missing_data() -> None:
    blocked = rank_opportunity(
        factors={"security": None, "liquidity": Decimal("0.5")},
        freshness={"security": "unverified"},
    )
    assert blocked["score"] is None
    scored = rank_opportunity(
        factors={
            "security": Decimal("1"),
            "liquidity": Decimal("0.8"),
            "momentum": None,
            "wallet_quality": Decimal("0.6"),
            "whale_activity": None,
            "narrative": None,
            "lifecycle": Decimal("0.6"),
            "holders": Decimal("0.7"),
            "adversarial": Decimal("1"),
            "execution_cost": None,
            "exit_liquidity": Decimal("0.5"),
            "downside": None,
        },
        freshness={"momentum": "unverified"},
    )
    complete = rank_opportunity(
        factors={
            "security": Decimal("1"),
            "liquidity": Decimal("0.8"),
            "momentum": Decimal("0.7"),
            "wallet_quality": Decimal("0.6"),
            "whale_activity": Decimal("0.5"),
            "narrative": Decimal("0.5"),
            "lifecycle": Decimal("0.6"),
            "holders": Decimal("0.7"),
            "adversarial": Decimal("1"),
            "execution_cost": Decimal("0.8"),
            "exit_liquidity": Decimal("0.5"),
            "downside": Decimal("0.7"),
        },
        freshness={},
    )
    assert scored["score"] is not None and complete["score"] is not None
    assert Decimal(scored["score"]) < Decimal(complete["score"])
    mse_missing = score_opportunity(
        mcie_verdict="pass",
        market_data_reliable=True,
        price_usd=Decimal("1"),
        liquidity_usd=Decimal("80000"),
        volume_60m_usd=Decimal("50000"),
        min_volume_usd=Decimal("40000"),
        top10_pct_ex_infra=Decimal("0.20"),
        top10_max_pct=Decimal("0.25"),
        momentum=Decimal("0.04"),
        qualified_smart_money=True,
        wie_cluster_risk=False,
        htis_quality=Decimal("0.7"),
        adversarial_assessed=False,
    )
    assert mse_missing["status"] == "blocked"


def test_mev_exit_adversarial_tournament_and_capital() -> None:
    mev = execution_preflight(
        simulation_ok=True,
        quote_age_seconds=2,
        max_quote_age_seconds=20,
        slippage_bps=40,
        max_slippage_bps=150,
        priority_fee=1000,
        max_priority_fee=1_000_000,
        instructions_valid=True,
        routes=[{"name": "jupiter", "out_amount": "10"}],
        authorized=False,
    )
    assert mev["allowed"] is False
    assert mev["authorization_bypassed"] is False
    assert mev["mev_risk_eliminated"] is False
    hold = adaptive_exit(
        gain=Decimal("0.08"),
        momentum_direction="up",
        volatility=Decimal("0.05"),
        liquidity_change=Decimal("0"),
        distribution=False,
        already_partial=False,
        hold_seconds=12,
    )
    assert hold["recommendation"] == "hold"
    assert hold["mandatory_plus_15_exit"] is False
    assert hold["executable_order"] is False
    partial = optimize_exit(
        entry_price_usd=Decimal("1.00"),
        current_price_usd=Decimal("1.25"),
        quantity=Decimal("10"),
        liquidity_change=Decimal("0"),
        whale_distribution=None,
        already_partial=False,
        trailing_triggered=False,
        stop_triggered=False,
    )
    assert partial["action"] == "partial_exit"
    flags = adversarial_indicators(
        wash_failed=True,
        sybil=True,
        coordinated=True,
        abnormal_volume=True,
        holder_concentration=True,
        liquidity_manipulation=False,
        creator_linked=True,
        unusual_pattern=True,
        pump_dump=True,
    )
    assert flags["recommended_action"] == "reject"
    shadow = tournament_shadow_result(
        live_pipeline_blocked=False,
        auto_promoted_live=False,
        sample_size=8,
        hit_rate=Decimal("0.95"),
        cost_adjusted_pnl=Decimal("1.2"),
        max_drawdown=Decimal("0.1"),
        walk_forward_passed=False,
    )
    assert shadow["blocks_live_pipeline"] is False
    assert shadow["auto_modifies_live_policy"] is False
    blocked = allocate_capital(
        available_usd=Decimal("100"),
        reserved_usd=Decimal("90"),
        requested_usd=Decimal("20"),
        liquidity_usd=Decimal("50000"),
        open_positions=1,
        max_positions=5,
        token_exposure_usd=Decimal("0"),
        max_token_exposure_usd=Decimal("50"),
        portfolio_exposure_usd=Decimal("90"),
        max_portfolio_exposure_usd=Decimal("100"),
        protected_reserve_usd=Decimal("25"),
        drawdown_pct=Decimal("0.01"),
        max_drawdown_pct=Decimal("0.20"),
    )
    assert blocked["allocated_usd"] is None
    allowed = allocate_capital(
        available_usd=Decimal("1000"),
        reserved_usd=Decimal("100"),
        requested_usd=Decimal("50"),
        liquidity_usd=Decimal("80000"),
        open_positions=1,
        max_positions=5,
        token_exposure_usd=Decimal("0"),
        max_token_exposure_usd=Decimal("200"),
        portfolio_exposure_usd=Decimal("100"),
        max_portfolio_exposure_usd=Decimal("800"),
        protected_reserve_usd=Decimal("25"),
        drawdown_pct=Decimal("0.01"),
        max_drawdown_pct=Decimal("0.20"),
    )
    assert allowed["allocated_usd"] is not None
    assert allowed["uses_reserved_capital"] is False


def test_risk_authorization_stays_independent_of_specialists() -> None:
    challenged = challenge_handoff(
        {
            "filter": {"decision": "pass"},
            "analyst": {"decision": "trade_candidate"},
            "risk": {"decision": "approve"},
            "executor": {"decision": "propose"},
        },
        {
            "mcie_verdict": "pass",
            "adversarial_high_risk": False,
            "opportunity_status": "scored",
            "selected_families": ["independent"],
            "new_trades_eligible": True,
            "consensus_auto_trade": False,
            "predictive_influence_live": False,
            "specialist_authorizes_trade": True,
        },
    )
    assert challenged["allow"] is False
    assert "specialist_must_not_authorize_trade" in challenged["reasons"]
