"""Persisted specialist outputs, health, and lifecycle transitions."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from mtip.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class SpecialistOutput(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "specialist_outputs"
    __table_args__ = (
        UniqueConstraint(
            "component",
            "scope_key",
            "contract_version",
            name="uq_specialist_outputs_component_scope_version",
        ),
        Index("ix_specialist_outputs_component_processed", "component", "processed_at"),
        CheckConstraint("authorizes_trade IS FALSE", name="authorizes_trade"),
    )

    component: Mapped[str] = mapped_column(String(64), nullable=False)
    contract_version: Mapped[str] = mapped_column(String(16), nullable=False)
    scope_key: Mapped[str] = mapped_column(String(80), nullable=False, default="platform")
    token_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=True
    )
    chain_slug: Mapped[str | None] = mapped_column(String(32), nullable=True)
    result: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    data_freshness: Mapped[str] = mapped_column(String(32), nullable=False, default="unverified")
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    warnings: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    recommended_next_action: Mapped[str] = mapped_column(String(64), nullable=False)
    authorizes_trade: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    event_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class SpecialistHealth(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "specialist_health"
    __table_args__ = (UniqueConstraint("component", name="uq_specialist_health_component"),)

    component: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="idle")
    suspended: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    input_events: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_events: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    data_freshness: Mapped[str] = mapped_column(String(32), nullable=False, default="unverified")
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(256), nullable=True)
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class TokenLifecycleTransition(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "token_lifecycle_transitions"
    __table_args__ = (
        Index("ix_token_lifecycle_transitions_token_time", "token_id", "observed_at"),
    )

    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=False
    )
    from_stage: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_stage: Mapped[str] = mapped_column(String(32), nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class OpportunityRankingHistory(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Append-only ranking snapshot. Scores are never stored as profit probabilities."""

    __tablename__ = "opportunity_ranking_history"
    __table_args__ = (
        Index("ix_opportunity_ranking_history_token_time", "token_id", "observed_at"),
    )

    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=False
    )
    rank: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    score: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="blocked")
    explanation: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
