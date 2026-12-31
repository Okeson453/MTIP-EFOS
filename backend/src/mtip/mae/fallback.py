"""Deterministic fallback decisions used when Grok is unavailable.

These records are labeled fallback. They are not LLM responses.
"""

from __future__ import annotations

from typing import Any, Literal, cast

from mtip.mae.schemas import (
    AnalystOutput,
    ExecutorOutput,
    FilterOutput,
    LoggerOutput,
    RiskOutput,
    ScoutOutput,
)


def analyst_band(
    score: float | None,
) -> Literal["reject", "watchlist", "trade_candidate", "high_conviction"]:
    if score is None or score < 0.60:
        return "reject"
    if score < 0.75:
        return "watchlist"
    if score < 0.85:
        return "trade_candidate"
    return "high_conviction"


def fallback_decision(
    agent: str,
    facts: dict[str, Any],
    previous: dict[str, Any] | None,
    history: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    if agent == "scout":
        discovered = bool(facts.get("token_id") and facts.get("mcie_verdict"))
        scout = ScoutOutput(
            agent="scout",
            decision="discovered" if discovered else "skip",
            confidence=0.4 if discovered else 0.0,
            evidence={
                "source": "deterministic_fallback",
                "address": facts.get("address"),
                "mcie_verdict": facts.get("mcie_verdict"),
                "opportunity_status": facts.get("opportunity_status"),
                "launch_hunter": (facts.get("specialist_outputs") or {}).get("LaunchHunter"),
                "lifecycle": facts.get("lifecycle_stage"),
                "cross_chain": (facts.get("specialist_outputs") or {}).get("CrossChainIntel"),
                "copy_signal_status": facts.get("copy_signal_status"),
                "copy_wallet_qualification": facts.get("copy_wallet_qualification"),
            },
            reasons=["grok_unavailable_monitoring_continues"],
        )
        return scout.model_dump(mode="json")
    if agent == "filter":
        verdict = str(facts.get("mcie_verdict") or "reject")
        if verdict not in {"pass", "reject", "quarantine"}:
            verdict = "reject"
        filtered = FilterOutput(
            agent="filter",
            decision=cast(Literal["pass", "reject", "quarantine"], verdict),
            confidence=0.7 if verdict != "pass" else 0.5,
            evidence={
                "source": "deterministic_fallback",
                "mcie_verdict": facts.get("mcie_verdict"),
                "security_assessment": facts.get("security_assessment") or {},
                "adversarial": (facts.get("specialist_outputs") or {}).get("AdversarialDetector"),
                "social": (facts.get("specialist_outputs") or {}).get("SocialAuthenticity"),
            },
            reasons=["mcie_verdict_applied", "grok_unavailable"],
        )
        return filtered.model_dump(mode="json")
    if agent == "analyst":
        prior_filter = (previous or {}).get("decision")
        score = facts.get("opportunity_score")
        numeric = float(score) if isinstance(score, (int, float, str)) and score != "" else None
        if prior_filter != "pass" or facts.get("opportunity_status") != "scored":
            numeric = None
            decision: Literal["reject", "watchlist", "trade_candidate", "high_conviction"] = (
                "reject"
            )
            reasons = ["filter_or_opportunity_blocked", "grok_unavailable"]
        else:
            decision = analyst_band(numeric)
            reasons = ["mse_opportunity_score_used", "grok_unavailable"]
        analyzed = AnalystOutput(
            agent="analyst",
            decision=decision,
            confidence=0.4,
            evidence={
                "source": "deterministic_fallback",
                "opportunity_score": facts.get("opportunity_score"),
                "opportunity_status": facts.get("opportunity_status"),
                "momentum": (facts.get("specialist_outputs") or {}).get("EarlyMomentum"),
                "whales": (facts.get("specialist_outputs") or {}).get("WhaleTracker"),
                "ranker": (facts.get("specialist_outputs") or {}).get("OpportunityRanker"),
            },
            reasons=reasons,
            score=numeric,
        )
        return analyzed.model_dump(mode="json")
    if agent == "risk":
        risk = RiskOutput(
            agent="risk",
            decision="suspend",
            confidence=1.0,
            evidence={
                "source": "deterministic_fallback",
                "filter": (history.get("filter") or {}).get("decision"),
                "analyst": (history.get("analyst") or {}).get("decision"),
            },
            reasons=["required_grok_risk_authorization_unavailable"],
            recommendation="suspend_new_trade_proposals",
        )
        return risk.model_dump(mode="json")
    if agent == "executor":
        executor = ExecutorOutput(
            agent="executor",
            decision="suspend",
            confidence=1.0,
            evidence={"source": "deterministic_fallback"},
            reasons=["new_trade_proposals_suspended"],
            side=None,
            size_usd=None,
        )
        return executor.model_dump(mode="json")
    classification: Literal[
        "discovery", "rejection", "watch", "proposal", "suspension", "error"
    ] = "suspension"
    if (history.get("filter") or {}).get("decision") in {"reject", "quarantine"}:
        classification = "rejection"
    logged = LoggerOutput(
        agent="logger",
        decision="recorded",
        confidence=1.0,
        evidence={"source": "deterministic_fallback", "history": _history_summary(history)},
        reasons=["fallback_handoff_recorded"],
        classification=classification,
        summary="Deterministic fallback completed. New trade proposals remain suspended.",
    )
    return logged.model_dump(mode="json")


def apply_machine_gates(
    agent: str,
    payload: dict[str, Any],
    facts: dict[str, Any],
    history: dict[str, dict[str, Any]],
    *,
    grok_available: bool,
) -> dict[str, Any]:
    gated = dict(payload)
    reasons = list(gated.get("reasons") or [])
    if agent == "filter":
        mcie = str(facts.get("mcie_verdict") or "reject")
        if mcie != "pass" and gated.get("decision") == "pass":
            gated["decision"] = mcie if mcie in {"reject", "quarantine"} else "reject"
            reasons.append("mcie_pass_required")
        if facts.get("adversarial_high_risk") is not False and gated.get("decision") == "pass":
            gated["decision"] = "quarantine"
            reasons.append(
                "adversarial_high_risk"
                if facts.get("adversarial_high_risk") is True
                else "adversarial_assessment_unavailable"
            )
    if agent == "analyst":
        filter_decision = (history.get("filter") or {}).get("decision")
        score = gated.get("score")
        numeric = float(score) if isinstance(score, (int, float)) else None
        if filter_decision != "pass" or facts.get("opportunity_status") != "scored":
            gated["decision"] = "reject"
            gated["score"] = None
            reasons.append("analyst_blocked_by_filter_or_mse")
        elif numeric is None:
            gated["decision"] = "reject"
            reasons.append("analyst_score_missing")
        else:
            gated["decision"] = analyst_band(numeric)
    if agent == "risk":
        filter_decision = (history.get("filter") or {}).get("decision")
        analyst = history.get("analyst") or {}
        score = analyst.get("score")
        numeric = float(score) if isinstance(score, (int, float)) else None
        integrity_ok = bool(facts.get("new_trades_eligible"))
        if not grok_available:
            gated["decision"] = "suspend"
            reasons.append("grok_unavailable")
        elif filter_decision != "pass":
            gated["decision"] = "reject"
            reasons.append("filter_did_not_pass")
        elif numeric is None or numeric < 0.75:
            gated["decision"] = "reject"
            reasons.append("analyst_score_below_trade_threshold")
        elif not integrity_ok:
            gated["decision"] = "reject"
            reasons.append("market_data_integrity_failed")
    if agent == "executor":
        risk_decision = (history.get("risk") or {}).get("decision")
        if not grok_available or risk_decision != "approve":
            gated["decision"] = "suspend" if not grok_available else "skip"
            gated["side"] = None
            gated["size_usd"] = None
            reasons.append("executor_cannot_propose")
        else:
            gated["decision"] = "propose"
            gated["side"] = gated.get("side") or "buy"
            gated["size_usd"] = None
    gated["reasons"] = reasons
    return gated


def _history_summary(history: dict[str, dict[str, Any]]) -> dict[str, Any]:
    return {
        name: {"decision": row.get("decision"), "score": row.get("score")}
        for name, row in history.items()
    }
