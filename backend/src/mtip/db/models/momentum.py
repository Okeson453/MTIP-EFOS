"""Persisted momentum continuation assessments, decisions, and outcome reviews."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Index, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from mtip.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class MomentumContinuationConfig(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "momentum_continuation_configs"
    __table_args__ = (UniqueConstraint("profile", name="uq_momentum_continuation_configs_profile"),)

    profile: Mapped[str] = mapped_column(String(64), nullable=False, default="default")
    max_data_age_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=120)
    max_monitor_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=3600)
    strategy_expiry_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    weights: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class MomentumContinuationAssessment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "momentum_continuation_assessments"
    __table_args__ = (
        UniqueConstraint("token_id", name="uq_momentum_continuation_assessments_token_id"),
        Index("ix_momentum_continuation_assessments_state", "classification"),
    )

    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=False
    )
    position_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("positions.id", ondelete="SET NULL"), nullable=True
    )
    score: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    classification: Mapped[str] = mapped_column(String(48), nullable=False)
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    direction: Mapped[str | None] = mapped_column(String(16), nullable=True)
    regime: Mapped[str | None] = mapped_column(String(48), nullable=True)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class MomentumDecisionEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "momentum_decision_events"
    __table_args__ = (Index("ix_momentum_decision_events_token_time", "token_id", "observed_at"),)

    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=False
    )
    position_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("positions.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    classification: Mapped[str] = mapped_column(String(48), nullable=False)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class MomentumOutcomeReview(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "momentum_outcome_reviews"
    __table_args__ = (Index("ix_momentum_outcome_reviews_token_time", "token_id", "observed_at"),)

    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=False
    )
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
