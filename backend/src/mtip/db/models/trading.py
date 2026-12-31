"""Strategies, proposals, orders, positions, balances, and receipts."""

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


class TradingStrategy(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "trading_strategies"
    __table_args__ = (
        UniqueConstraint("name", "version", name="uq_trading_strategies_name_version"),
        CheckConstraint(
            "family IN ("
            "'smart_money', 'independent', 'hybrid', 'chase_high', "
            "'falling_knife', 'short_hype', 'short_breakdown'"
            ")",
            name="family",
        ),
        CheckConstraint(
            "market_regime IN ("
            "'bull', 'bear', 'sideways', 'high_volatility', "
            "'low_liquidity', 'crash_stress', 'unknown'"
            ")",
            name="market_regime",
        ),
        CheckConstraint(
            "evaluation_state IN ('insufficient_sample', 'validated')",
            name="evaluation_state",
        ),
    )

    name: Mapped[str] = mapped_column(String(128), nullable=False)
    family: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    entry_rules: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    exit_rules: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    sizing_rules: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    risk_params: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    confidence_score: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    market_regime: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown")
    performance_history: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    evaluation_state: Mapped[str] = mapped_column(
        String(32), nullable=False, default="insufficient_sample"
    )
    comparison_rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_evaluated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class StrategyTournamentRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One tournament evaluation. Live promotion is never granted by this record."""

    __tablename__ = "strategy_tournament_runs"

    strategy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("trading_strategies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    stage: Mapped[str] = mapped_column(String(32), nullable=False)
    paper_eligible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    live_authorized: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    degraded: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    suspended: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class StrategySelection(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Regime-based strategy selection. Unselected strategies do not open positions."""

    __tablename__ = "strategy_selections"
    __table_args__ = (UniqueConstraint("token_id", name="uq_strategy_selections_token_id"),)

    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=False
    )
    regime: Mapped[str] = mapped_column(String(32), nullable=False)
    selected_families: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    blocked_families: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    short_supported: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    reasons: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class StrategySignal(Base):
    """Strategy signal time series. Hypertable partitioned on emitted_at."""

    __tablename__ = "strategy_signals"
    __table_args__ = (Index("ix_strategy_signals_strategy_emitted", "strategy_id", "emitted_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    emitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), primary_key=True, nullable=False
    )
    strategy_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("trading_strategies.id", ondelete="CASCADE"),
        nullable=False,
    )
    token_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="SET NULL"), nullable=True
    )
    direction: Mapped[str] = mapped_column(String(16), nullable=False)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class TradeProposal(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "trade_proposals"
    __table_args__ = (
        CheckConstraint("side IN ('buy', 'sell')", name="side"),
        CheckConstraint(
            "status IN ('draft', 'pending_risk', 'approved', 'rejected', 'expired', 'executed')",
            name="status",
        ),
        CheckConstraint(
            "mode IN ('paper', 'live')",
            name="mode",
        ),
    )

    correlation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    strategy_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trading_strategies.id", ondelete="SET NULL"), nullable=True
    )
    side: Mapped[str] = mapped_column(String(8), nullable=False)
    size_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    analyst_score: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    mode: Mapped[str] = mapped_column(String(8), nullable=False, default="paper")


class Order(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_orders_idempotency_key"),
        UniqueConstraint("proposal_id", name="uq_orders_proposal_id"),
        CheckConstraint("side IN ('buy', 'sell')", name="side"),
        CheckConstraint(
            "status IN ('pending', 'submitted', 'partial', 'filled', 'cancelled', 'failed')",
            name="status",
        ),
        CheckConstraint("mode IN ('paper', 'live')", name="mode"),
        CheckConstraint("result_label IN ('paper', 'live')", name="result_label"),
    )

    proposal_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trade_proposals.id", ondelete="SET NULL"), nullable=True
    )
    chain_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("chains.id", ondelete="RESTRICT"), nullable=False
    )
    wallet_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="SET NULL"), nullable=True
    )
    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="RESTRICT"), nullable=False
    )
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    side: Mapped[str] = mapped_column(String(8), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending", index=True)
    mode: Mapped[str] = mapped_column(String(8), nullable=False)
    requested_qty: Mapped[Decimal] = mapped_column(Numeric(78, 18), nullable=False)
    filled_qty: Mapped[Decimal] = mapped_column(Numeric(78, 18), nullable=False, default=0)
    tx_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    venue: Mapped[str | None] = mapped_column(String(64), nullable=True)
    slippage_bps: Mapped[int | None] = mapped_column(Integer, nullable=True)
    priority_fee_native: Mapped[Decimal | None] = mapped_column(Numeric(38, 18), nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    result_label: Mapped[str] = mapped_column(String(16), nullable=False, default="live")
    route: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Position(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "positions"
    __table_args__ = (
        CheckConstraint("mode IN ('paper', 'live')", name="mode"),
        CheckConstraint("status IN ('open', 'closing', 'closed')", name="status"),
        Index("ix_positions_mode_status", "mode", "status"),
    )

    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="RESTRICT"), nullable=False
    )
    wallet_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="SET NULL"), nullable=True
    )
    strategy_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trading_strategies.id", ondelete="SET NULL"), nullable=True
    )
    mode: Mapped[str] = mapped_column(String(8), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="open")
    quantity: Mapped[Decimal] = mapped_column(Numeric(78, 18), nullable=False)
    avg_entry_price_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 18), nullable=True)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PortfolioBalance(Base):
    """Portfolio balance snapshots. Hypertable partitioned on as_of."""

    __tablename__ = "portfolio_balances"
    __table_args__ = (
        CheckConstraint("mode IN ('paper', 'live')", name="mode"),
        CheckConstraint("source IN ('ledger', 'chain')", name="source"),
        Index("ix_portfolio_balances_mode_as_of", "mode", "as_of"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    as_of: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), primary_key=True, nullable=False
    )
    mode: Mapped[str] = mapped_column(String(8), nullable=False)
    chain_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("chains.id", ondelete="RESTRICT"), nullable=True
    )
    asset_symbol: Mapped[str] = mapped_column(String(32), nullable=False)
    token_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="SET NULL"), nullable=True
    )
    balance: Mapped[Decimal] = mapped_column(Numeric(78, 18), nullable=False)
    source: Mapped[str] = mapped_column(String(16), nullable=False)


class TransactionReceipt(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "transaction_receipts"
    __table_args__ = (
        UniqueConstraint("chain_id", "tx_hash", name="uq_transaction_receipts_chain_tx"),
        CheckConstraint(
            "confirmation_status IN ('pending', 'confirmed', 'failed', 'dropped')",
            name="confirmation_status",
        ),
        CheckConstraint("result_label IN ('paper', 'live')", name="result_label"),
    )

    order_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("orders.id", ondelete="SET NULL"), nullable=True, index=True
    )
    chain_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("chains.id", ondelete="RESTRICT"), nullable=False
    )
    tx_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    confirmation_status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    fee_native: Mapped[Decimal | None] = mapped_column(Numeric(38, 18), nullable=True)
    slot_or_block: Mapped[int | None] = mapped_column(Integer, nullable=True)
    raw: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    result_label: Mapped[str] = mapped_column(String(16), nullable=False, default="live")
