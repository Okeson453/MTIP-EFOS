"""EOIU Phase 6 adversarial detection and MEV execution protection."""

from __future__ import annotations

from decimal import Decimal

from mtip.intel.adversarial import adversarial_verdict, mev_verdict
from mtip.mse.scoring import score_opportunity


def test_adversarial_flags_wash_artificial_sybil_and_liquidity() -> None:
    clean = adversarial_verdict(
        wash_failed=False,
        volume_usd=Decimal("1000"),
        holder_count=80,
        social_artificial=False,
        sybil_cluster=False,
        liquidity_removed=False,
    )
    assert clean["high_risk"] is False
    risky = adversarial_verdict(
        wash_failed=True,
        volume_usd=Decimal("80000"),
        holder_count=4,
        social_artificial=True,
        sybil_cluster=True,
        liquidity_removed=True,
    )
    assert risky["high_risk"] is True
    assert "wash_trading" in risky["reasons"]
    assert "artificial_volume" in risky["reasons"]
    assert "sybil_cluster" in risky["reasons"]
    assert "liquidity_manipulation" in risky["reasons"]


def test_mev_guardian_rejects_failed_simulation_and_elevated_sandwich() -> None:
    failed = mev_verdict(
        simulation_ok=False,
        slippage_bps=50,
        max_slippage_bps=150,
        liquidity_usd=Decimal("80000"),
        priority_fee=1000,
        max_priority_fee=5000,
    )
    assert failed["allowed"] is False
    sandwich = mev_verdict(
        simulation_ok=True,
        slippage_bps=150,
        max_slippage_bps=150,
        liquidity_usd=Decimal("5000"),
        priority_fee=1000,
        max_priority_fee=5000,
    )
    assert sandwich["allowed"] is False
    assert sandwich["sandwich_risk"] == "elevated"
    ok = mev_verdict(
        simulation_ok=True,
        slippage_bps=40,
        max_slippage_bps=150,
        liquidity_usd=Decimal("80000"),
        priority_fee=1000,
        max_priority_fee=5000,
    )
    assert ok["allowed"] is True
    assert ok["sandwich_risk"] == "contained"
    missing_liquidity = mev_verdict(
        simulation_ok=True,
        slippage_bps=40,
        max_slippage_bps=150,
        liquidity_usd=None,
        priority_fee=1000,
        max_priority_fee=5000,
    )
    assert missing_liquidity["allowed"] is False
    assert "liquidity_unverified_for_mev" in missing_liquidity["reasons"]
    configured_only = mev_verdict(
        simulation_ok=True,
        slippage_bps=None,
        max_slippage_bps=150,
        liquidity_usd=Decimal("80000"),
        priority_fee=1000,
        max_priority_fee=5000,
        configured_slippage_bps=150,
    )
    assert configured_only["allowed"] is True
    assert configured_only["sandwich_risk"] == "contained"
    missing_fee = mev_verdict(
        simulation_ok=True,
        slippage_bps=40,
        max_slippage_bps=150,
        liquidity_usd=Decimal("80000"),
        priority_fee=None,
        max_priority_fee=5000,
    )
    assert missing_fee["allowed"] is False
    assert "priority_fee_unverified" in missing_fee["reasons"]


def test_adversarial_high_risk_blocks_opportunity_score() -> None:
    blocked = score_opportunity(
        mcie_verdict="pass",
        market_data_reliable=True,
        price_usd=Decimal("1"),
        liquidity_usd=Decimal("80000"),
        volume_60m_usd=Decimal("90000"),
        min_volume_usd=Decimal("40000"),
        top10_pct_ex_infra=Decimal("0.10"),
        top10_max_pct=Decimal("0.25"),
        momentum=Decimal("0.04"),
        qualified_smart_money=True,
        wie_cluster_risk=False,
        htis_quality=Decimal("0.6"),
        adversarial_high_risk=True,
    )
    assert blocked["score"] is None
    assert blocked["status"] == "blocked"
    assert "adversarial market risk is high" in blocked["reasons"]
