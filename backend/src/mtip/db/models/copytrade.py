"""Copy-trading persistence. Simulated fills are never live realized PnL."""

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


class CopyTradingConfig(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "copy_trading_configs"
    __table_args__ = (
        UniqueConstraint("profile", name="uq_copy_trading_configs_profile"),
        CheckConstraint("mode IN ('direct', 'intelligent', 'consensus')", name="mode"),
        CheckConstraint(
            "sizing_mode IN ('fixed', 'percent', 'confidence', 'liquidity')",
            name="sizing_mode",
        ),
    )

    profile: Mapped[str] = mapped_column(String(64), nullable=False, default="default")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    mode: Mapped[str] = mapped_column(String(16), nullable=False, default="intelligent")
    sizing_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="confidence")
    max_signal_age_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=120)
    max_entry_deviation: Mapped[Decimal] = mapped_column(
        Numeric(8, 6), nullable=False, default=Decimal("0.08")
    )
    fixed_allocation_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    max_allocation_pct: Mapped[Decimal] = mapped_column(
        Numeric(8, 6), nullable=False, default=Decimal("0.05")
    )
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class TrackedCopyWallet(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "tracked_copy_wallets"
    __table_args__ = (
        UniqueConstraint("wallet_id", name="uq_tracked_copy_wallets_wallet_id"),
        CheckConstraint(
            "maturity IN ('established', 'emerging', 'unclassified')",
            name="maturity",
        ),
        CheckConstraint(
            "qualification_status IN ('qualified', 'emerging_watch', 'rejected', 'unscored')",
            name="qualification_status",
        ),
        Index("ix_tracked_copy_wallets_status", "qualification_status", "maturity"),
    )

    wallet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="CASCADE"), nullable=False
    )
    maturity: Mapped[str] = mapped_column(String(16), nullable=False, default="unclassified")
    qualification_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="unscored"
    )
    reliability_score: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CopyWalletEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "copy_wallet_events"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_copy_wallet_events_idempotency"),
        Index("ix_copy_wallet_events_wallet_time", "wallet_id", "observed_at"),
    )

    idempotency_key: Mapped[str] = mapped_column(String(191), nullable=False)
    wallet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="CASCADE"), nullable=False
    )
    token_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="SET NULL"), nullable=True
    )
    signature: Mapped[str] = mapped_column(String(128), nullable=False)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    genuine_purchase: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source_price_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 18), nullable=True)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CopyWalletPosition(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "copy_wallet_positions"
    __table_args__ = (
        UniqueConstraint("wallet_id", "token_id", name="uq_copy_wallet_positions_wallet_token"),
    )

    wallet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="CASCADE"), nullable=False
    )
    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=False
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(78, 18), nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="open")
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CopySignal(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "copy_signals"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_copy_signals_idempotency"),
        CheckConstraint("mode IN ('direct', 'intelligent', 'consensus')", name="mode"),
        Index("ix_copy_signals_status_time", "status", "observed_at"),
    )

    idempotency_key: Mapped[str] = mapped_column(String(191), nullable=False)
    mode: Mapped[str] = mapped_column(String(16), nullable=False)
    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=False
    )
    source_wallet_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="SET NULL"), nullable=True
    )
    source_event_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("copy_wallet_events.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="observed")
    reasons: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CopyOrder(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "copy_orders"
    __table_args__ = (
        UniqueConstraint("signal_id", name="uq_copy_orders_signal_id"),
        Index("ix_copy_orders_status", "status"),
    )

    signal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("copy_signals.id", ondelete="CASCADE"), nullable=False
    )
    proposal_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trade_proposals.id", ondelete="SET NULL"), nullable=True
    )
    paper_trade_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("paper_trades.id", ondelete="SET NULL"), nullable=True
    )
    size_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending_risk")
    result_label: Mapped[str] = mapped_column(String(16), nullable=False, default="paper")
    reasons: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class FollowerCopyPosition(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "follower_copy_positions"
    __table_args__ = (Index("ix_follower_copy_positions_status", "status"),)

    copy_order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("copy_orders.id", ondelete="CASCADE"), nullable=False
    )
    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="RESTRICT"), nullable=False
    )
    source_wallet_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="SET NULL"), nullable=True
    )
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(78, 18), nullable=True)
    entry_price_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 18), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="open")
    hold_reason: Mapped[str | None] = mapped_column(String(128), nullable=True)
    result_label: Mapped[str] = mapped_column(String(16), nullable=False, default="paper")
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CopyAttribution(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "copy_attributions"
    __table_args__ = (UniqueConstraint("copy_order_id", name="uq_copy_attributions_order_id"),)

    copy_order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("copy_orders.id", ondelete="CASCADE"), nullable=False
    )
    source_wallet_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="SET NULL"), nullable=True
    )
    source_signature: Mapped[str | None] = mapped_column(String(128), nullable=True)
    source_entry_price_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 18), nullable=True)
    source_exit_price_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 18), nullable=True)
    follower_entry_price_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 18), nullable=True)
    follower_exit_price_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 18), nullable=True)
    follower_net_pnl_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
