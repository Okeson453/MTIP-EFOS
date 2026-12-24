"""Typed event envelope contract."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from mtip.core.time import utcnow


class EventEnvelope(BaseModel):
    """Canonical event envelope used by every MTIP producer and consumer."""

    model_config = ConfigDict(extra="forbid")

    event_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    event_type: str = Field(min_length=3, max_length=128)
    event_version: int = Field(default=1, ge=1)
    occurred_at: datetime = Field(default_factory=utcnow)
    correlation_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    causation_id: uuid.UUID | None = None
    idempotency_key: str = Field(min_length=8, max_length=128)
    producer: str = Field(min_length=2, max_length=64)
    payload: dict[str, Any] = Field(default_factory=dict)
    headers: dict[str, str] = Field(default_factory=dict)

    @field_validator("event_type")
    @classmethod
    def dotted_event_type(cls, value: str) -> str:
        if "." not in value:
            raise ValueError("event_type must be dotted, e.g. system.health.checked")
        return value

    def topic(self, prefix: str) -> str:
        family = self.event_type.split(".", 1)[0]
        return f"{prefix}.{family}"
