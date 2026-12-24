"""MAE constants, permissions, and status values."""

from __future__ import annotations

from mtip.core.subsystems import AGENT_HANDOFF

AGENTS = AGENT_HANDOFF
CLASSIFIER_AGENTS = frozenset({"scout", "logger"})
REASONING_AGENTS = frozenset({"filter", "analyst", "risk", "executor"})

AGENT_PERMISSIONS: dict[str, frozenset[str]] = {
    "scout": frozenset({"read_market", "emit_discovery"}),
    "filter": frozenset({"read_security", "emit_verdict"}),
    "analyst": frozenset({"read_quant", "emit_score"}),
    "risk": frozenset({"recommend_risk"}),
    "executor": frozenset({"propose_trade"}),
    "logger": frozenset({"write_audit"}),
}

FORBIDDEN_AGENT_PERMISSIONS = frozenset(
    {"sign_transaction", "hold_private_key", "bypass_mcie", "bypass_risk"}
)

RUNTIME_STATUSES = (
    "idle",
    "running",
    "degraded_no_xai_key",
    "fallback_suspended",
    "failed",
)

HANDOFF_PREDECESSOR: dict[str, str | None] = {
    "scout": None,
    "filter": "scout",
    "analyst": "filter",
    "risk": "analyst",
    "executor": "risk",
    "logger": "executor",
}
