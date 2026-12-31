"""Adaptive profit state, executable quotes, decisions, and capital release."""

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


class ProfitCaptureConfig(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "profit_capture_configs"
    __table_args__ = (UniqueConstraint("profile", name="uq_profit_capture_configs_profile"),)

    profile: Mapped[str] = mapped_column(String(64), nullable=False, default="default")
    partial_fraction: Mapped[Decimal] = mapped_column(
        Numeric(8, 6), nullable=False, default=Decimal("0.40")
    )
    max_quote_age_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    strategy_max_duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class ExecutableSellQuote(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "executable_sell_quotes"
    __table_args__ = (Index("ix_executable_sell_quotes_token_time", "token_id", "observed_at"),)

    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=False
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(78, 18), nullable=False)
    proceeds_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    stale: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class PositionProfitState(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "position_profit_states"
    __table_args__ = (
        UniqueConstraint("position_id", name="uq_position_profit_states_position_id"),
        CheckConstraint(
            "state IN ("
            "'OPENING','OPEN','PROFIT_EVALUATION','PROFIT_PROTECTION',"
            "'PARTIAL_EXIT_PENDING','PARTIALLY_CLOSED','EXIT_PENDING',"
            "'CLOSED','EXIT_FAILED','RECOVERY_REQUIRED'"
            ")",
            name="state",
        ),
    )

    position_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("positions.id", ondelete="CASCADE"), nullable=False
    )
    state: Mapped[str] = mapped_column(String(32), nullable=False, default="OPEN")
    remaining_quantity: Mapped[Decimal | None] = mapped_column(Numeric(78, 18), nullable=True)
    remaining_cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    high_water_proceeds_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    trail_pct: Mapped[Decimal | None] = mapped_column(Numeric(8, 6), nullable=True)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ProfitDecisionEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "profit_decision_events"
    __table_args__ = (
        Index("ix_profit_decision_events_position_time", "position_id", "observed_at"),
    )

    position_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("positions.id", ondelete="CASCADE"), nullable=False
    )
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CapitalReleaseEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "capital_release_events"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_capital_release_events_idempotency"),
    )

    idempotency_key: Mapped[str] = mapped_column(String(191), nullable=False)
    position_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("positions.id", ondelete="CASCADE"), nullable=False
    )
    released_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    partial: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
