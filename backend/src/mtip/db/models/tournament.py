"""Phase 7 strategy registry, versions, evaluations, experiments, and allocations."""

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


class StrategyRegistryEntry(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "strategy_registry_entries"
    __table_args__ = (
        UniqueConstraint("strategy_id", name="uq_strategy_registry_entries_strategy_id"),
        Index("ix_strategy_registry_entries_status", "status"),
    )

    strategy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trading_strategies.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="DRAFT")
    definition: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    performance_history: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class StrategyVersionRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "strategy_version_records"
    __table_args__ = (
        UniqueConstraint(
            "strategy_id",
            "version",
            name="uq_strategy_version_records_strategy_version",
        ),
    )

    strategy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trading_strategies.id", ondelete="CASCADE"), nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    definition: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class StrategyLifecycleEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "strategy_lifecycle_events"
    __table_args__ = (
        Index("ix_strategy_lifecycle_events_strategy_time", "strategy_id", "observed_at"),
    )

    strategy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trading_strategies.id", ondelete="CASCADE"), nullable=False
    )
    from_status: Mapped[str | None] = mapped_column(String(16), nullable=True)
    to_status: Mapped[str] = mapped_column(String(16), nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class TournamentEvaluation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "tournament_evaluations"
    __table_args__ = (
        Index("ix_tournament_evaluations_strategy_time", "strategy_id", "observed_at"),
    )

    strategy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trading_strategies.id", ondelete="CASCADE"), nullable=False
    )
    rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    conditions: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class OptimizationExperiment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "optimization_experiments"
    __table_args__ = (
        Index("ix_optimization_experiments_strategy_time", "strategy_id", "observed_at"),
    )

    strategy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trading_strategies.id", ondelete="CASCADE"), nullable=False
    )
    seed: Mapped[int] = mapped_column(Integer, nullable=False)
    applied: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AllocationRecommendation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "allocation_recommendations"

    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    available_capital_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class StrategyCapitalReservation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "strategy_capital_reservations"
    __table_args__ = (Index("ix_strategy_capital_reservations_status", "status"),)

    strategy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trading_strategies.id", ondelete="CASCADE"), nullable=False
    )
    amount_usd: Mapped[Decimal] = mapped_column(Numeric(38, 8), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="recommended")
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
