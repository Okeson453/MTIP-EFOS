"""EOIU Phase 10 Decision Checker challenges."""

from __future__ import annotations

from mtip.mae.decision_checker import challenge_handoff
from mtip.mae.fallback import apply_machine_gates


def test_checker_blocks_adversarial_and_unselected_proposals() -> None:
    history = {
        "filter": {"decision": "pass"},
        "analyst": {"decision": "trade_candidate", "score": 0.8},
        "risk": {"decision": "approve"},
        "executor": {"decision": "propose"},
    }
    blocked = challenge_handoff(
        history,
        {
            "mcie_verdict": "pass",
            "adversarial_high_risk": True,
            "opportunity_status": "scored",
            "selected_families": [],
            "new_trades_eligible": True,
            "consensus_auto_trade": False,
            "predictive_influence_live": False,
        },
    )
    assert blocked["allow"] is False
    assert blocked["signed"] is False
    assert blocked["authorized"] is False
    assert "adversarial_high_risk" in blocked["reasons"]
    assert "no_regime_selected_strategy" in blocked["reasons"]


def test_checker_allows_only_a_complete_safe_handoff() -> None:
    history = {
        "filter": {"decision": "pass"},
        "analyst": {"decision": "trade_candidate", "score": 0.8},
        "risk": {"decision": "approve"},
        "executor": {"decision": "propose"},
    }
    allowed = challenge_handoff(
        history,
        {
            "mcie_verdict": "pass",
            "adversarial_high_risk": False,
            "opportunity_status": "scored",
            "selected_families": ["chase_high"],
            "new_trades_eligible": True,
            "consensus_auto_trade": False,
            "predictive_influence_live": False,
        },
    )
    assert allowed["allow"] is True
    assert allowed["decision"] == "allow"


def test_filter_gate_quarantines_adversarial_high_risk() -> None:
    gated = apply_machine_gates(
        "filter",
        {"decision": "pass", "reasons": []},
        {"mcie_verdict": "pass", "adversarial_high_risk": True},
        {},
        grok_available=True,
    )
    assert gated["decision"] == "quarantine"
    assert "adversarial_high_risk" in gated["reasons"]
    missing = apply_machine_gates(
        "filter",
        {"decision": "pass", "reasons": []},
        {"mcie_verdict": "pass"},
        {},
        grok_available=True,
    )
    assert missing["decision"] == "quarantine"
    assert "adversarial_assessment_unavailable" in missing["reasons"]
