"""Phase 9 accounting snapshots, cashflows, compounding, and reservations."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Boolean, DateTime, Index, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from mtip.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class CompoundingConfig(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "compounding_configs"
    __table_args__ = (UniqueConstraint("profile", name="uq_compounding_configs_profile"),)

    profile: Mapped[str] = mapped_column(String(64), nullable=False, default="default")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    reinvestment_fraction: Mapped[Decimal] = mapped_column(
        Numeric(6, 4), nullable=False, default=Decimal("1.0000")
    )
    daily_objective_pct: Mapped[Decimal] = mapped_column(
        Numeric(8, 4), nullable=False, default=Decimal("2.5000")
    )
    protected_reserve_usd: Mapped[Decimal] = mapped_column(
        Numeric(38, 8), nullable=False, default=Decimal("25")
    )


class PortfolioCashflow(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "portfolio_cashflows"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_portfolio_cashflows_idempotency"),
        Index("ix_portfolio_cashflows_book_time", "book", "observed_at"),
    )

    idempotency_key: Mapped[str] = mapped_column(String(191), nullable=False)
    book: Mapped[str] = mapped_column(String(16), nullable=False, default="paper")
    chain: Mapped[str | None] = mapped_column(String(32), nullable=True)
    wallet_address: Mapped[str | None] = mapped_column(String(128), nullable=True)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    amount_usd: Mapped[Decimal] = mapped_column(Numeric(38, 8), nullable=False)
    trading_profit: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class PortfolioAccountingSnapshot(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "portfolio_accounting_snapshots"
    __table_args__ = (Index("ix_portfolio_accounting_snapshots_book_time", "book", "observed_at"),)

    book: Mapped[str] = mapped_column(String(16), nullable=False, default="paper")
    starting_capital_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    starting_of_day_equity_usd: Mapped[Decimal | None] = mapped_column(
        Numeric(38, 8), nullable=True
    )
    current_equity_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    compounded_capital_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    realized_net_pnl_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    unrealized_pnl_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    reserved_capital_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    deployed_capital_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class DailyPerformanceRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "daily_performance_records"
    __table_args__ = (
        UniqueConstraint("book", "period_start", name="uq_daily_performance_records_book_period"),
    )

    book: Mapped[str] = mapped_column(String(16), nullable=False, default="paper")
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    starting_of_day_equity_usd: Mapped[Decimal | None] = mapped_column(
        Numeric(38, 8), nullable=True
    )
    daily_net_return_pct: Mapped[Decimal | None] = mapped_column(Numeric(18, 8), nullable=True)
    realized_pnl_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    unrealized_pnl_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CompoundingEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "compounding_events"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_compounding_events_idempotency"),
    )

    idempotency_key: Mapped[str] = mapped_column(String(191), nullable=False)
    book: Mapped[str] = mapped_column(String(16), nullable=False, default="paper")
    realized_net_pnl_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    reinvested_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    compounded_capital_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    used_unrealized: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class Phase9CapitalReservation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "phase9_capital_reservations"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_phase9_capital_reservations_idempotency"),
        Index("ix_phase9_capital_reservations_status", "status"),
    )

    idempotency_key: Mapped[str] = mapped_column(String(191), nullable=False)
    book: Mapped[str] = mapped_column(String(16), nullable=False, default="paper")
    strategy_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    token: Mapped[str | None] = mapped_column(String(128), nullable=True)
    amount_usd: Mapped[Decimal] = mapped_column(Numeric(38, 8), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class RiskLimitDeviation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "risk_limit_deviations"
    __table_args__ = (Index("ix_risk_limit_deviations_time", "observed_at"),)

    limit_name: Mapped[str] = mapped_column(String(64), nullable=False)
    observed: Mapped[str] = mapped_column(String(64), nullable=False)
    configured: Mapped[str] = mapped_column(String(64), nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
