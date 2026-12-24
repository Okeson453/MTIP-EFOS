from __future__ import annotations

import pytest

from mtip.config import Settings
from mtip.core.errors import ConfigurationError, SigningIsolationError
from mtip.integrations.grok.client import GrokClient, GrokUnavailableError
from mtip.mae.fallback import analyst_band, apply_machine_gates, fallback_decision
from mtip.mae.persist import facts_hash
from mtip.mae.schemas import AGENT_SCHEMAS, FilterOutput
from mtip.mae.types import (
    AGENT_PERMISSIONS,
    AGENTS,
    FORBIDDEN_AGENT_PERMISSIONS,
    HANDOFF_PREDECESSOR,
)
from mtip.subsystems.agents import AGENTS as REGISTERED_AGENTS


def _settings(**overrides: object) -> Settings:
    values = {
        "_env_file": None,
        "database_url": "postgresql+asyncpg://mtip:mtip@localhost:5432/mtip",
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


def test_handoff_order_and_permissions() -> None:
    assert AGENTS == ("scout", "filter", "analyst", "risk", "executor", "logger")
    assert REGISTERED_AGENTS == AGENTS
    assert HANDOFF_PREDECESSOR["filter"] == "scout"
    assert HANDOFF_PREDECESSOR["executor"] == "risk"
    for agent, permissions in AGENT_PERMISSIONS.items():
        assert permissions.isdisjoint(FORBIDDEN_AGENT_PERMISSIONS)
        if agent == "executor":
            assert "sign_transaction" not in permissions
            assert "propose_trade" in permissions


def test_filter_schema_rejects_unknown_decision() -> None:
    with pytest.raises(ValueError):
        FilterOutput(
            agent="filter",
            decision="approve",  # type: ignore[arg-type]
            confidence=0.5,
            evidence={},
        )


def test_fallback_never_fabricates_grok_or_proposals() -> None:
    facts = {
        "token_id": "tok",
        "address": "mint",
        "mcie_verdict": "reject",
        "opportunity_status": "blocked",
        "opportunity_score": None,
        "new_trades_eligible": False,
    }
    history: dict[str, dict] = {}
    previous = None
    for agent in AGENTS:
        payload = fallback_decision(agent, facts, previous, history)
        payload = apply_machine_gates(agent, payload, facts, history, grok_available=False)
        AGENT_SCHEMAS[agent].model_validate(payload)
        history[agent] = payload
        previous = payload
        assert payload["evidence"]["source"] == "deterministic_fallback"
    assert history["filter"]["decision"] == "reject"
    assert history["analyst"]["decision"] == "reject"
    assert history["risk"]["decision"] == "suspend"
    assert history["executor"]["decision"] == "suspend"
    assert history["logger"]["classification"] == "rejection"


def test_filter_cannot_pass_when_mcie_rejects() -> None:
    facts = {"mcie_verdict": "reject", "opportunity_status": "blocked", "new_trades_eligible": True}
    gated = apply_machine_gates(
        "filter",
        {
            "agent": "filter",
            "decision": "pass",
            "confidence": 0.9,
            "evidence": {},
            "reasons": [],
        },
        facts,
        {},
        grok_available=True,
    )
    assert gated["decision"] == "reject"
    assert "mcie_pass_required" in gated["reasons"]


def test_executor_cannot_propose_without_risk_approval() -> None:
    facts = {"mcie_verdict": "pass", "opportunity_status": "scored", "new_trades_eligible": True}
    history = {
        "filter": {"decision": "pass"},
        "analyst": {"decision": "trade_candidate", "score": 0.8},
        "risk": {"decision": "suspend"},
    }
    gated = apply_machine_gates(
        "executor",
        {
            "agent": "executor",
            "decision": "propose",
            "confidence": 0.9,
            "evidence": {},
            "reasons": [],
            "side": "buy",
            "size_usd": "100",
        },
        facts,
        history,
        grok_available=True,
    )
    assert gated["decision"] == "skip"
    assert gated["size_usd"] is None


def test_analyst_bands() -> None:
    assert analyst_band(0.59) == "reject"
    assert analyst_band(0.60) == "watchlist"
    assert analyst_band(0.75) == "trade_candidate"
    assert analyst_band(0.85) == "high_conviction"


def test_facts_hash_is_stable() -> None:
    left = facts_hash({"token_id": "a", "mcie_verdict": "reject", "assessed_at": "t1"})
    right = facts_hash({"token_id": "a", "mcie_verdict": "reject", "assessed_at": "t2"})
    assert left == right
    assert len(left) == 64
    changed = facts_hash({"token_id": "a", "mcie_verdict": "pass"})
    assert changed != left


@pytest.mark.asyncio
async def test_grok_client_unavailable_without_key() -> None:
    client = GrokClient(_settings())
    assert client.configured is False
    with pytest.raises((ConfigurationError, GrokUnavailableError)):
        await client.complete_structured(
            agent="scout",
            system_prompt="x",
            user_payload={"symbol": "ABC"},
        )


def test_grok_cost_stays_unavailable_without_configured_rates() -> None:
    client = GrokClient(_settings())
    assert client.estimate_cost(prompt_tokens=10, completion_tokens=5) is None


def test_grok_client_rejects_secret_material_in_values() -> None:
    client = GrokClient(_settings())
    with pytest.raises(SigningIsolationError):
        client.reject_secret_material({"note": "seed_phrase must never appear"})
