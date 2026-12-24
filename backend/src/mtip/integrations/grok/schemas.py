"""Strict schemas for Grok structured outputs."""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class GrokStructuredResponse(BaseModel):
    """Every Grok response used by MTIP must validate against a schema."""

    model_config = ConfigDict(extra="forbid")

    agent: Literal["scout", "filter", "analyst", "executor", "risk", "logger"]
    decision: str
    confidence: float = Field(ge=0.0, le=1.0)
    evidence: dict[str, Any]
    model: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


class GrokUsage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    cost_usd: Decimal | None = None
    request_id: str | None = None
    fallback_model_used: bool = False
    tool_calls: int = 0


class GrokCallResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    payload: dict[str, Any]
    usage: GrokUsage
    raw_content: str
