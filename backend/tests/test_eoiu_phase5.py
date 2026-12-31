"""EOIU Phase 5 scoring gates, ranking honesty, and cross-chain security."""

from __future__ import annotations

from decimal import Decimal

from mtip.intel.cross_chain import evm_security_verdict, goplus_holder_count, normalize_symbol
from mtip.mse.scoring import score_opportunity


def _score(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "mcie_verdict": "pass",
        "market_data_reliable": True,
        "price_usd": Decimal("1"),
        "liquidity_usd": Decimal("80000"),
        "volume_60m_usd": Decimal("90000"),
        "min_volume_usd": Decimal("40000"),
        "top10_pct_ex_infra": Decimal("0.10"),
        "top10_max_pct": Decimal("0.25"),
        "momentum": Decimal("0.04"),
        "qualified_smart_money": True,
        "wie_cluster_risk": False,
        "htis_quality": Decimal("0.6"),
    }
    payload.update(overrides)
    return score_opportunity(**payload)  # type: ignore[arg-type]


def test_security_gate_blocks_even_when_other_factors_are_strong() -> None:
    blocked = _score(mcie_verdict="quarantine", social_verdict="observed")
    assert blocked["score"] is None
    assert blocked["status"] == "blocked"
    artificial = _score(social_verdict="artificial")
    assert artificial["score"] is None
    assert "social authenticity verdict is artificial" in artificial["reasons"]


def test_ranked_score_is_explainable_and_not_a_profit_probability() -> None:
    scored = _score(
        social_verdict="observed",
        lifecycle_stage="expansion",
        wallet_reliability=Decimal("0.7"),
        weights={"security": Decimal("0.40")},
    )
    assert scored["status"] == "scored"
    assert scored["probability_of_profit"] is None
    assert scored["weights"]["security"] == "0.40"
    assert "exit_feasibility" in scored["components"]
    assert scored["note"]


def test_evm_security_fail_closed_without_goplus() -> None:
    missing = evm_security_verdict(None)
    assert missing["verdict"] == "quarantine"
    honeypot = evm_security_verdict({"is_honeypot": "1"})
    assert honeypot["verdict"] == "quarantine"
    confirmed_honeypot = evm_security_verdict(
        {"is_honeypot": "1", "cannot_sell_all": "0", "sell_tax": "0.01"}
    )
    assert confirmed_honeypot["verdict"] == "reject"
    partial = evm_security_verdict({"is_honeypot": "0", "sell_tax": "0.01"})
    assert partial["verdict"] == "quarantine"
    clean = evm_security_verdict({"is_honeypot": "0", "cannot_sell_all": "0", "sell_tax": "0.01"})
    assert clean["verdict"] == "pass"
    mintable = evm_security_verdict(
        {
            "is_honeypot": "0",
            "cannot_sell_all": "0",
            "sell_tax": "0.01",
            "is_mintable": "1",
        }
    )
    assert mintable["verdict"] == "reject"
    assert "mintable" in mintable["reasons"]
    assert goplus_holder_count({"holder_count": "12"}) == 12
    assert goplus_holder_count({"holder_count": ""}) is None
    assert normalize_symbol("pepe") == "PEPE"
