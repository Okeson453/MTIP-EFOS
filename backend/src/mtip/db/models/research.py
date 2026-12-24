"""Backtests, replay runs, paper trades, and shadow portfolios.

Simulated results are never marked as live realized PnL.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from mtip.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class HistoricalBacktest(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "historical_backtests"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed', 'cancelled')",
            name="status",
        ),
        CheckConstraint(
            "kind IN ('strategy', 'wallet_follow', 'walk_forward', 'monte_carlo', 'regime')",
            name="kind",
        ),
    )

    strategy_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("trading_strategies.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    kind: Mapped[str] = mapped_column(String(32), nullable=False, default="strategy")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="queued")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    params: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    metrics: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    coverage: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    look_ahead_guard: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    includes_fees_and_slippage: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    result_label: Mapped[str] = mapped_column(String(16), nullable=False, default="simulated")


class PaperTrade(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "paper_trades"
    __table_args__ = (
        CheckConstraint("side IN ('buy', 'sell')", name="side"),
        CheckConstraint("mode = 'paper'", name="paper_mode_only"),
        CheckConstraint("status IN ('pending', 'filled', 'failed')", name="status"),
    )

    strategy_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trading_strategies.id", ondelete="SET NULL"), nullable=True
    )
    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    side: Mapped[str] = mapped_column(String(8), nullable=False)
    mode: Mapped[str] = mapped_column(String(8), nullable=False, default="paper")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="filled")
    quantity: Mapped[Decimal] = mapped_column(Numeric(78, 18), nullable=False)
    simulated_fill_price_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 18), nullable=True)
    fees_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    slippage_bps: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    delay_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    market_data_source: Mapped[str] = mapped_column(String(64), nullable=False)
    result_label: Mapped[str] = mapped_column(String(16), nullable=False, default="paper")


class ReplayRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "replay_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed', 'insufficient_coverage')",
            name="status",
        ),
    )

    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    coverage: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    summary: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    result_label: Mapped[str] = mapped_column(String(16), nullable=False, default="simulated")


class PaperAccount(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Independent paper cash ledger. Never mixed with live realized PnL."""

    __tablename__ = "paper_accounts"
    __table_args__ = (CheckConstraint("mode = 'paper'", name="paper_mode_only"),)

    profile: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, default="default")
    mode: Mapped[str] = mapped_column(String(8), nullable=False, default="paper")
    cash_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    equity_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    realized_pnl_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    capital_source: Mapped[str] = mapped_column(String(64), nullable=False, default="unconfigured")
    result_label: Mapped[str] = mapped_column(String(16), nullable=False, default="paper")
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ShadowPortfolio(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Shadow following of qualified wallets. Never presented as live profit."""

    __tablename__ = "shadow_portfolios"

    profile: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, default="default")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="idle")
    qualified_wallets: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cash_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    equity_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    simulated_pnl_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    result_label: Mapped[str] = mapped_column(String(16), nullable=False, default="shadow")
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ShadowTrade(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "shadow_trades"
    __table_args__ = (
        CheckConstraint("side IN ('buy', 'sell')", name="side"),
        CheckConstraint("status IN ('filled', 'failed', 'skipped')", name="status"),
    )

    wallet_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="SET NULL"), nullable=True
    )
    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    side: Mapped[str] = mapped_column(String(8), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(78, 18), nullable=True)
    simulated_fill_price_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 18), nullable=True)
    fees_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    slippage_bps: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    result_label: Mapped[str] = mapped_column(String(16), nullable=False, default="shadow")
