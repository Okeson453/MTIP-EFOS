"""Phase 6 predictive momentum, lifecycle, alerts, and outcome tables."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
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


class MomentumIntelligenceScore(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "momentum_intelligence_scores"
    __table_args__ = (
        UniqueConstraint("token_id", name="uq_momentum_intelligence_scores_token_id"),
    )

    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=False
    )
    score: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    direction: Mapped[str | None] = mapped_column(String(16), nullable=True)
    model_version: Mapped[str] = mapped_column(String(32), nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class LifecyclePrediction(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "lifecycle_predictions"
    __table_args__ = (UniqueConstraint("token_id", name="uq_lifecycle_predictions_token_id"),)

    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=False
    )
    stage: Mapped[str] = mapped_column(String(32), nullable=False)
    previous_stage: Mapped[str | None] = mapped_column(String(32), nullable=True)
    transition_probability: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    expected_next_stage: Mapped[str | None] = mapped_column(String(32), nullable=True)
    time_in_stage_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    model_version: Mapped[str] = mapped_column(String(32), nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    stage_started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class LifecyclePredictionTransition(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "lifecycle_prediction_transitions"
    __table_args__ = (
        Index("ix_lifecycle_prediction_transitions_token_time", "token_id", "observed_at"),
    )

    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=False
    )
    from_stage: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_stage: Mapped[str] = mapped_column(String(32), nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class PredictiveSignal(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "predictive_signals"
    __table_args__ = (Index("ix_predictive_signals_token_time", "token_id", "observed_at"),)

    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=False
    )
    continuation_probability: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    exhaustion_probability: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    reversal_probability: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    recommendation: Mapped[str] = mapped_column(String(48), nullable=False)
    model_version: Mapped[str] = mapped_column(String(32), nullable=False)
    influence_live: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class PredictionOutcome(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "prediction_outcomes"
    __table_args__ = (Index("ix_prediction_outcomes_token_time", "token_id", "observed_at"),)

    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=False
    )
    signal_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("predictive_signals.id", ondelete="SET NULL"), nullable=True
    )
    hit: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    false_positive: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    false_negative: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class MomentumAlert(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "momentum_alerts"
    __table_args__ = (Index("ix_momentum_alerts_token_time", "token_id", "observed_at"),)

    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=False
    )
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    kind: Mapped[str] = mapped_column(String(48), nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
