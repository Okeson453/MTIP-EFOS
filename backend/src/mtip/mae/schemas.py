"""Strict per-agent structured output schemas."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class AgentOutputBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent: str
    decision: str
    confidence: float = Field(ge=0.0, le=1.0)
    evidence: dict[str, Any]
    reasons: list[str] = Field(default_factory=list)


class ScoutOutput(AgentOutputBase):
    agent: Literal["scout"]
    decision: Literal["discovered", "watch", "skip"]


class FilterOutput(AgentOutputBase):
    agent: Literal["filter"]
    decision: Literal["pass", "reject", "quarantine"]


class AnalystOutput(AgentOutputBase):
    agent: Literal["analyst"]
    decision: Literal["reject", "watchlist", "trade_candidate", "high_conviction"]
    score: float | None = Field(default=None, ge=0.0, le=1.0)


class RiskOutput(AgentOutputBase):
    agent: Literal["risk"]
    decision: Literal["approve", "reject", "suspend"]
    recommendation: str


class ExecutorOutput(AgentOutputBase):
    agent: Literal["executor"]
    decision: Literal["propose", "skip", "suspend"]
    side: Literal["buy", "sell"] | None = None
    size_usd: str | None = None


class LoggerOutput(AgentOutputBase):
    agent: Literal["logger"]
    decision: Literal["recorded"]
    classification: Literal[
        "discovery",
        "rejection",
        "watch",
        "proposal",
        "suspension",
        "error",
    ]
    summary: str


AGENT_SCHEMAS: dict[str, type[AgentOutputBase]] = {
    "scout": ScoutOutput,
    "filter": FilterOutput,
    "analyst": AnalystOutput,
    "risk": RiskOutput,
    "executor": ExecutorOutput,
    "logger": LoggerOutput,
}
