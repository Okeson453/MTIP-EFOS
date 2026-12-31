"""Versioned specialist output contract. Specialists never authorize trades."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from mtip.core.time import utcnow

CONTRACT_VERSION = "1.0"
SPECIALISTS: tuple[str, ...] = (
    "LaunchHunter",
    "SmartMoneyMapper",
    "WhaleTracker",
    "NarrativeHunter",
    "SocialAuthenticity",
    "EarlyMomentum",
    "TokenLifecycle",
    "WalletReliability",
    "CrossChainIntel",
    "OpportunityRanker",
    "MEVGuardian",
    "ExitOptimizer",
    "AdversarialDetector",
    "StrategyTournament",
    "CapitalEfficiency",
)

MAE_ROUTING: dict[str, tuple[str, ...]] = {
    "scout": ("LaunchHunter", "TokenLifecycle", "CrossChainIntel"),
    "filter": ("AdversarialDetector", "SocialAuthenticity", "MEVGuardian"),
    "analyst": (
        "SmartMoneyMapper",
        "WhaleTracker",
        "NarrativeHunter",
        "EarlyMomentum",
        "WalletReliability",
        "OpportunityRanker",
    ),
    "risk": ("AdversarialDetector", "CapitalEfficiency", "MEVGuardian", "ExitOptimizer"),
    "executor": (),
    "logger": SPECIALISTS,
}


def specialist_output(
    *,
    component: str,
    token_id: str | None,
    chain: str | None,
    event_timestamp: datetime | None,
    result: dict[str, Any],
    confidence: str | None,
    data_freshness: str,
    evidence: dict[str, Any],
    warnings: list[str],
    recommended_next_action: str,
    input_refs: list[str],
) -> dict[str, Any]:
    if component not in SPECIALISTS:
        raise ValueError(f"unknown specialist {component}")
    return {
        "contract_version": CONTRACT_VERSION,
        "component": component,
        "token_id": token_id,
        "chain": chain,
        "event_timestamp": event_timestamp.isoformat() if event_timestamp else None,
        "processed_at": utcnow().isoformat(),
        "input_refs": input_refs,
        "result": result,
        "confidence": confidence,
        "data_freshness": data_freshness,
        "evidence": evidence,
        "warnings": warnings,
        "recommended_next_action": recommended_next_action,
        "authorizes_trade": False,
        "mae_consumers": [agent for agent, names in MAE_ROUTING.items() if component in names],
    }
