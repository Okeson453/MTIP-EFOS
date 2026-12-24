"""Backtests and paper trades. Paper results are never marked as live PnL."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Numeric, String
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
    )

    strategy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("trading_strategies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="queued")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    params: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    metrics: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    look_ahead_guard: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    includes_fees_and_slippage: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class PaperTrade(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "paper_trades"
    __table_args__ = (
        CheckConstraint("side IN ('buy', 'sell')", name="side"),
        CheckConstraint("mode = 'paper'", name="paper_mode_only"),
    )

    strategy_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trading_strategies.id", ondelete="SET NULL"), nullable=True
    )
    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    side: Mapped[str] = mapped_column(String(8), nullable=False)
    mode: Mapped[str] = mapped_column(String(8), nullable=False, default="paper")
    quantity: Mapped[Decimal] = mapped_column(Numeric(78, 18), nullable=False)
    simulated_fill_price_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 18), nullable=True)
    fees_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    slippage_bps: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    market_data_source: Mapped[str] = mapped_column(String(64), nullable=False)
