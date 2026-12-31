from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from mtip.config import Settings
from mtip.events.envelope import EventEnvelope
from mtip.mse.catalog import strategy_definitions
from mtip.mse.comparison import evaluate_strategy_sample, rank_strategies
from mtip.mse.hybrid import evaluate_hybrid
from mtip.mse.independent import evaluate_independent
from mtip.mse.indicators import compute_indicators
from mtip.mse.regime import classify_regime
from mtip.mse.scoring import score_opportunity
from mtip.mse.smart_money import (
    evaluate_smart_money_entry,
    evaluate_smart_money_exit,
    risk_adjusted_size,
    wallet_is_qualified,
)


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://mtip:mtip@localhost:5432/mtip",
    )


def _bars(
    prices: list[str], volume: str = "10000", liquidity: str = "20000"
) -> list[dict[str, str]]:
    return [
        {"price_usd": price, "volume_60m_usd": volume, "liquidity_usd": liquidity}
        for price in prices
    ]


def test_strategy_catalog_persists_required_rule_sets() -> None:
    definitions = strategy_definitions(_settings())
    assert {item["family"] for item in definitions} == {
        "smart_money",
        "independent",
        "hybrid",
        "chase_high",
        "falling_knife",
        "short_hype",
        "short_breakdown",
    }
    for item in definitions:
        assert item["entry_rules"]
        assert item["exit_rules"]
        assert item["sizing_rules"]
        assert item["risk_params"]
        assert item["sizing_rules"]["never_copy_full_wallet_size"] is True
        assert item["risk_params"]["execution"] == "research_only"


def test_incomplete_or_unrealized_wallets_never_qualify() -> None:
    assert (
        wallet_is_qualified(
            wallet_complete=False,
            performance_complete=True,
            profitable=True,
            includes_unrealized_only=False,
            classifications=["smart_money"],
        )
        is False
    )
    assert (
        wallet_is_qualified(
            wallet_complete=True,
            performance_complete=True,
            profitable=True,
            includes_unrealized_only=True,
            classifications=["smart_money"],
        )
        is False
    )
    assert (
        wallet_is_qualified(
            wallet_complete=True,
            performance_complete=True,
            profitable=False,
            includes_unrealized_only=False,
            classifications=["consistently_profitable"],
        )
        is False
    )
    assert (
        wallet_is_qualified(
            wallet_complete=True,
            performance_complete=True,
            profitable=True,
            includes_unrealized_only=False,
            classifications=["early_buyer"],
        )
        is False
    )
    assert (
        wallet_is_qualified(
            wallet_complete=True,
            performance_complete=True,
            profitable=True,
            includes_unrealized_only=False,
            classifications=["smart_money"],
        )
        is True
    )


def test_smart_money_does_not_blindly_copy_stale_or_unsecured_entries() -> None:
    now = datetime(2026, 12, 24, tzinfo=UTC)
    blocked = evaluate_smart_money_entry(
        qualified=True,
        purchase_observed=True,
        purchased_at=now - timedelta(hours=48),
        mcie_verdict="reject",
        market_data_reliable=True,
        liquidity_usd=Decimal("50000"),
        price_usd=Decimal("1.2"),
        entry_price_usd=Decimal("1.0"),
        now=now,
    )
    assert blocked["direction"] == "blocked"
    assert blocked["blind_copy"] is False
    assert blocked["viable"] is False
    viable = evaluate_smart_money_entry(
        qualified=True,
        purchase_observed=True,
        purchased_at=now - timedelta(hours=2),
        mcie_verdict="pass",
        market_data_reliable=True,
        liquidity_usd=Decimal("50000"),
        price_usd=Decimal("1.05"),
        entry_price_usd=Decimal("1.0"),
        now=now,
    )
    assert viable["direction"] == "buy"
    assert viable["viable"] is True
    sizing = risk_adjusted_size(
        max_position_pct=Decimal("0.10"),
        liquidity_usd=None,
        confidence=Decimal("0.8"),
    )
    assert sizing["blocked"] is True
    assert sizing["size_fraction"] is None
    sold = evaluate_smart_money_exit(
        purchase_observed=True,
        qualified_wallet_sold=True,
        mcie_verdict="pass",
        liquidity_usd=Decimal("50000"),
    )
    assert sold["direction"] == "exit"
    assert sold["exit"] is True
    hold = evaluate_smart_money_exit(
        purchase_observed=True,
        qualified_wallet_sold=False,
        mcie_verdict="pass",
        liquidity_usd=Decimal("50000"),
    )
    assert hold["direction"] == "hold"
    assert hold["exit"] is False


def test_independent_indicators_require_verified_bars() -> None:
    insufficient = compute_indicators(_bars(["1", "1.1"]))
    assert insufficient["sufficient"] is False
    assert insufficient["entry"] is False
    breakout = compute_indicators(
        [
            {
                "price_usd": price,
                "volume_60m_usd": volume,
                "liquidity_usd": "25000",
            }
            for price, volume in (
                ("1.00", "10000"),
                ("1.01", "10000"),
                ("1.02", "11000"),
                ("1.03", "12000"),
                ("1.04", "13000"),
                ("1.20", "40000"),
            )
        ]
    )
    assert breakout["sufficient"] is True
    assert breakout["momentum_breakout"] is True
    assert breakout["volume_expansion"] is True
    evaluation = evaluate_independent(
        [
            {
                "price_usd": price,
                "volume_60m_usd": volume,
                "liquidity_usd": "25000",
            }
            for price, volume in (
                ("1.00", "10000"),
                ("1.01", "10000"),
                ("1.02", "11000"),
                ("1.03", "12000"),
                ("1.04", "13000"),
                ("1.20", "40000"),
            )
        ],
        mcie_verdict="reject",
        market_data_reliable=True,
    )
    assert evaluation["trade_candidate"] is False
    if evaluation["entry"]:
        assert evaluation["direction"] == "watch"


def test_hybrid_fails_closed_without_mcie_pass() -> None:
    result = evaluate_hybrid(
        mcie_verdict="reject",
        market_data_reliable=True,
        liquidity_usd=Decimal("50000"),
        volume_60m_usd=Decimal("80000"),
        smart_money={"viable": True},
        independent={"trade_candidate": True, "exit": False},
        top10_pct_ex_infra=Decimal("0.10"),
        top10_max_pct=Decimal("0.25"),
        wie_cluster_risk=False,
        htis_trader_quality=Decimal("0.7"),
    )
    assert result["direction"] == "blocked"
    assert result["fail_closed"] is True


def test_opportunity_score_is_null_when_security_or_integrity_fails() -> None:
    blocked = score_opportunity(
        mcie_verdict="reject",
        market_data_reliable=True,
        price_usd=Decimal("1"),
        liquidity_usd=Decimal("50000"),
        volume_60m_usd=Decimal("80000"),
        min_volume_usd=Decimal("40000"),
        top10_pct_ex_infra=Decimal("0.10"),
        top10_max_pct=Decimal("0.25"),
        momentum=Decimal("0.04"),
        qualified_smart_money=False,
        wie_cluster_risk=False,
        htis_quality=None,
    )
    assert blocked["score"] is None
    assert blocked["status"] == "blocked"
    unreliable = score_opportunity(
        mcie_verdict="pass",
        market_data_reliable=False,
        price_usd=Decimal("1"),
        liquidity_usd=Decimal("50000"),
        volume_60m_usd=Decimal("80000"),
        min_volume_usd=Decimal("40000"),
        top10_pct_ex_infra=None,
        top10_max_pct=Decimal("0.25"),
        momentum=None,
        qualified_smart_money=False,
        wie_cluster_risk=False,
        htis_quality=None,
    )
    assert unreliable["score"] is None
    scored = score_opportunity(
        mcie_verdict="pass",
        market_data_reliable=True,
        price_usd=Decimal("1"),
        liquidity_usd=Decimal("50000"),
        volume_60m_usd=Decimal("80000"),
        min_volume_usd=Decimal("40000"),
        top10_pct_ex_infra=Decimal("0.10"),
        top10_max_pct=Decimal("0.25"),
        momentum=Decimal("0.04"),
        qualified_smart_money=True,
        wie_cluster_risk=False,
        htis_quality=Decimal("0.6"),
    )
    assert scored["status"] == "scored"
    assert scored["score"] is not None
    assert Decimal(str(scored["score"])) > 0


def test_regime_stays_unknown_without_enough_verified_series() -> None:
    result = classify_regime({"a": _bars(["1", "1.1"])})
    assert result["regime"] == "unknown"
    crash = classify_regime(
        {
            "a": _bars(["1.00", "0.95", "0.90", "0.80", "0.70"]),
            "b": _bars(["2.00", "1.90", "1.70", "1.50", "1.30"]),
            "c": _bars(["3.00", "2.80", "2.50", "2.20", "1.90"]),
        }
    )
    assert crash["regime"] in {
        "crash_stress",
        "high_volatility",
        "bear",
        "low_liquidity",
    }


def test_comparison_never_ranks_insufficient_samples() -> None:
    small = [
        {"emitted_at": f"2026-12-01T00:0{index}:00+00:00", "follow_through": "0.10"}
        for index in range(5)
    ]
    evaluation = evaluate_strategy_sample(small)
    assert evaluation["evaluation_state"] == "insufficient_sample"
    assert evaluation["rank_eligible"] is False
    assert evaluation["realized_pnl"] is None
    ranked = rank_strategies(
        [
            {**evaluation, "name": "smart-money-following"},
            {
                **evaluate_strategy_sample(
                    [
                        {
                            "emitted_at": f"2026-11-{day:02d}T00:00:00+00:00",
                            "follow_through": "0.05" if day % 2 == 0 else "-0.01",
                        }
                        for day in range(1, 32)
                    ]
                ),
                "name": "independent-quantitative",
            },
        ]
    )
    insufficient = next(item for item in ranked if item["name"] == "smart-money-following")
    validated = next(item for item in ranked if item["name"] == "independent-quantitative")
    assert insufficient["comparison_rank"] is None
    assert insufficient["promotion"] == "held_insufficient_sample"
    assert validated["evaluation_state"] == "validated"
    assert validated["comparison_rank"] == 1
    assert validated["out_of_sample"]["sample_size"] >= 10


def test_mse_events_use_mtip_mse_topic() -> None:
    envelope = EventEnvelope(
        event_type="mse.signal.emitted",
        idempotency_key="idem-mse-1",
        producer="mse",
    )
    assert envelope.topic("mtip") == "mtip.mse"
