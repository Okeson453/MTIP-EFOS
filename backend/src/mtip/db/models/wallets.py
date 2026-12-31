"""Wallet, trader, transaction, holder, and performance models."""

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


class Wallet(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "wallets"
    __table_args__ = (
        UniqueConstraint("chain_id", "address", name="uq_wallets_chain_address"),
        Index("ix_wallets_classification", "classification"),
    )

    chain_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("chains.id", ondelete="RESTRICT"), nullable=False
    )
    address: Mapped[str] = mapped_column(String(128), nullable=False)
    label: Mapped[str | None] = mapped_column(String(128), nullable=True)
    classification: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_infrastructure: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    first_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="discovered")
    tags: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    is_monitored: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    reconstruction_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending"
    )
    last_reconstructed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    data_complete: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    classifications: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    reputation_score: Mapped[Decimal | None] = mapped_column(Numeric(8, 4), nullable=True)
    reputation: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    fingerprint: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class WalletCluster(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "wallet_clusters"
    __table_args__ = (
        CheckConstraint(
            "confidence IN ('verified', 'probable', 'weak')",
            name="confidence",
        ),
    )

    chain_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("chains.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    cluster_type: Mapped[str] = mapped_column(String(64), nullable=False)
    confidence: Mapped[str] = mapped_column(String(16), nullable=False)
    method: Mapped[str] = mapped_column(String(64), nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    member_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class WalletClusterMember(Base):
    __tablename__ = "wallet_cluster_members"

    cluster_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("wallet_clusters.id", ondelete="CASCADE"),
        primary_key=True,
    )
    wallet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("wallets.id", ondelete="CASCADE"),
        primary_key=True,
    )
    membership_confidence: Mapped[str] = mapped_column(String(16), nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class WalletRelationship(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "wallet_relationships"
    __table_args__ = (
        UniqueConstraint(
            "source_wallet_id",
            "target_wallet_id",
            "relationship_type",
            name="uq_wallet_relationships_edge",
        ),
        CheckConstraint(
            "strength IN ('verified', 'probable', 'weak')",
            name="strength",
        ),
        CheckConstraint("source_wallet_id <> target_wallet_id", name="distinct_wallets"),
        Index("ix_wallet_relationships_source", "source_wallet_id"),
        Index("ix_wallet_relationships_target", "target_wallet_id"),
        Index("ix_wallet_relationships_strength_observed", "strength", "last_observed_at"),
    )

    chain_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("chains.id", ondelete="RESTRICT"), nullable=False
    )
    source_wallet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="CASCADE"), nullable=False
    )
    target_wallet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="CASCADE"), nullable=False
    )
    relationship_type: Mapped[str] = mapped_column(String(64), nullable=False)
    strength: Mapped[str] = mapped_column(String(16), nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    first_observed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_observed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class Trader(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "traders"

    display_name: Mapped[str] = mapped_column(String(128), nullable=False)
    primary_wallet_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="SET NULL"), nullable=True, index=True
    )
    classification: Mapped[str | None] = mapped_column(String(64), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(1024), nullable=True)


class Transaction(Base):
    """Canonical transaction ledger row. Hypertable partitioned on block_time."""

    __tablename__ = "transactions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'confirmed', 'failed', 'dropped')",
            name="status",
        ),
        Index("ix_transactions_chain_block_time", "chain_id", "block_time"),
        Index("ix_transactions_from_wallet", "from_wallet_id"),
        Index("ix_transactions_tx_hash", "tx_hash"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    block_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), primary_key=True, nullable=False
    )
    chain_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("chains.id", ondelete="RESTRICT"), nullable=False
    )
    tx_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    block_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    fee_native: Mapped[Decimal | None] = mapped_column(Numeric(38, 18), nullable=True)
    from_wallet_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="SET NULL"), nullable=True
    )
    to_wallet_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="SET NULL"), nullable=True
    )
    raw: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    chain_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    reconciled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ledger_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class TokenHolder(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "token_holders"
    __table_args__ = (
        UniqueConstraint("token_id", "wallet_id", name="uq_token_holders_token_wallet"),
        Index("ix_token_holders_token_share", "token_id", "share"),
    )

    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=False
    )
    wallet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="CASCADE"), nullable=False
    )
    balance: Mapped[Decimal] = mapped_column(Numeric(78, 0), nullable=False)
    share: Mapped[Decimal | None] = mapped_column(Numeric(18, 10), nullable=True)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_infrastructure: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class HistoricalBalance(Base):
    """Point-in-time wallet token balances. Hypertable partitioned on as_of."""

    __tablename__ = "historical_balances"
    __table_args__ = (
        Index("ix_historical_balances_wallet_token_as_of", "wallet_id", "token_id", "as_of"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    as_of: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), primary_key=True, nullable=False
    )
    wallet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="CASCADE"), nullable=False
    )
    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=False
    )
    balance: Mapped[Decimal] = mapped_column(Numeric(78, 0), nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False)


class WalletPerformance(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Deterministic wallet metrics. Rows exist only after real reconstruction."""

    __tablename__ = "wallet_performance"
    __table_args__ = (
        UniqueConstraint("wallet_id", "window", "as_of", name="uq_wallet_performance_window"),
        CheckConstraint(
            "\"window\" IN ('7d', '30d', '90d', 'lifetime')",
            name="window",
        ),
        Index(
            "ix_wallet_performance_window_flags",
            "window",
            "profitable",
            "includes_unrealized_only",
            "data_complete",
        ),
    )

    wallet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    window: Mapped[str] = mapped_column(String(16), nullable=False)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    win_rate: Mapped[Decimal | None] = mapped_column(Numeric(8, 6), nullable=True)
    average_roi: Mapped[Decimal | None] = mapped_column(Numeric(18, 8), nullable=True)
    median_roi: Mapped[Decimal | None] = mapped_column(Numeric(18, 8), nullable=True)
    realized_pnl_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    profit_factor: Mapped[Decimal | None] = mapped_column(Numeric(18, 8), nullable=True)
    max_drawdown: Mapped[Decimal | None] = mapped_column(Numeric(18, 8), nullable=True)
    trade_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    includes_unrealized_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    data_complete: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    average_winning_trade_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    average_losing_trade_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    sharpe_ratio: Mapped[Decimal | None] = mapped_column(Numeric(18, 8), nullable=True)
    sortino_ratio: Mapped[Decimal | None] = mapped_column(Numeric(18, 8), nullable=True)
    median_hold_seconds: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    early_entry_accuracy: Mapped[Decimal | None] = mapped_column(Numeric(8, 6), nullable=True)
    exit_efficiency: Mapped[Decimal | None] = mapped_column(Numeric(8, 6), nullable=True)
    consistency_score: Mapped[Decimal | None] = mapped_column(Numeric(8, 6), nullable=True)
    unrealized_pnl_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    profitable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    classifications: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    completeness: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    activity: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
