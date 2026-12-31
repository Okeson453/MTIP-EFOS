"""Independent Decision Checker. It challenges the handoff and never signs or authorizes."""

from __future__ import annotations

from typing import Any


def challenge_handoff(
    history: dict[str, dict[str, Any]],
    facts: dict[str, Any],
) -> dict[str, Any]:
    reasons: list[str] = []
    filt = history.get("filter") or {}
    analyst = history.get("analyst") or {}
    risk = history.get("risk") or {}
    executor = history.get("executor") or {}
    if filt.get("decision") == "pass" and facts.get("mcie_verdict") != "pass":
        reasons.append("filter_passed_without_mcie_pass")
    if filt.get("decision") == "pass" and facts.get("adversarial_high_risk") is not False:
        reasons.append(
            "adversarial_high_risk"
            if facts.get("adversarial_high_risk") is True
            else "adversarial_assessment_unavailable"
        )
    if (
        analyst.get("decision") in {"trade_candidate", "high_conviction"}
        and filt.get("decision") != "pass"
    ):
        reasons.append("analyst_advanced_without_filter_pass")
    if facts.get("opportunity_status") != "scored" and analyst.get("decision") in {
        "trade_candidate",
        "high_conviction",
    }:
        reasons.append("analyst_advanced_without_scored_opportunity")
    selected = facts.get("selected_families") or []
    if executor.get("decision") == "propose" and not selected:
        reasons.append("no_regime_selected_strategy")
    if risk.get("decision") == "approve" and not facts.get("new_trades_eligible"):
        reasons.append("risk_approved_while_trades_ineligible")
    if executor.get("decision") == "propose" and risk.get("decision") != "approve":
        reasons.append("executor_proposed_without_risk_approval")
    if facts.get("consensus_auto_trade") is True:
        reasons.append("consensus_must_not_auto_trade")
    if facts.get("predictive_influence_live") is True:
        reasons.append("predictive_model_must_not_influence_live")
    if facts.get("specialist_authorizes_trade") is True:
        reasons.append("specialist_must_not_authorize_trade")
    if facts.get("phase8_authorizes_trade") is True:
        reasons.append("phase8_must_not_authorize_trade")
    if facts.get("phase8_live_execution_authorized") is True:
        reasons.append("phase8_must_not_authorize_live_execution")
    if facts.get("phase9_authorizes_trade") is True:
        reasons.append("phase9_must_not_authorize_trade")
    if executor.get("decision") == "propose" and facts.get("specialist_authorizes_trade") is True:
        reasons.append("executor_received_specialist_authorization")
    return {
        "allow": not reasons,
        "decision": "allow" if not reasons else "challenge",
        "reasons": reasons,
        "independent": True,
        "signed": False,
        "authorized": False,
    }
