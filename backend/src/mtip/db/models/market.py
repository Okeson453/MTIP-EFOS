"""Token, pair, pool, launch, and token-performance models."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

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
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from mtip.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Token(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "tokens"
    __table_args__ = (
        UniqueConstraint("chain_id", "address", name="uq_tokens_chain_address"),
        Index("ix_tokens_chain_symbol", "chain_id", "symbol"),
    )

    chain_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("chains.id", ondelete="RESTRICT"), nullable=False
    )
    address: Mapped[str] = mapped_column(String(128), nullable=False)
    symbol: Mapped[str | None] = mapped_column(String(32), nullable=True)
    name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    decimals: Mapped[int | None] = mapped_column(Integer, nullable=True)
    token_standard: Mapped[str | None] = mapped_column(String(32), nullable=True)
    mint_authority: Mapped[str | None] = mapped_column(String(128), nullable=True)
    freeze_authority: Mapped[str | None] = mapped_column(String(128), nullable=True)
    mint_authority_revoked: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    freeze_authority_revoked: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    metadata_uri: Mapped[str | None] = mapped_column(String(512), nullable=True)
    first_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class TradingPair(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "trading_pairs"
    __table_args__ = (
        UniqueConstraint("chain_id", "pair_address", name="uq_trading_pairs_chain_address"),
        CheckConstraint("base_token_id <> quote_token_id", name="distinct_tokens"),
    )

    chain_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("chains.id", ondelete="RESTRICT"), nullable=False
    )
    base_token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    quote_token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    venue: Mapped[str] = mapped_column(String(64), nullable=False)
    pair_address: Mapped[str] = mapped_column(String(128), nullable=False)
    first_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class LiquidityPool(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "liquidity_pools"
    __table_args__ = (
        UniqueConstraint("chain_id", "pool_address", name="uq_liquidity_pools_chain_address"),
    )

    chain_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("chains.id", ondelete="RESTRICT"), nullable=False
    )
    trading_pair_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trading_pairs.id", ondelete="SET NULL"), nullable=True
    )
    token_a_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="RESTRICT"), nullable=False
    )
    token_b_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="RESTRICT"), nullable=False
    )
    dex: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    pool_address: Mapped[str] = mapped_column(String(128), nullable=False)
    pool_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    lp_mint: Mapped[str | None] = mapped_column(String(128), nullable=True)
    lp_locked: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    lp_burned: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    lock_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class TokenLaunch(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "token_launches"
    __table_args__ = (UniqueConstraint("token_id", name="uq_token_launches_token_id"),)

    chain_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("chains.id", ondelete="RESTRICT"), nullable=False
    )
    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=False
    )
    launchpad: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    deployer_wallet_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="SET NULL"), nullable=True
    )
    launched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    initial_liquidity_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 18), nullable=True)
    migrated_pool_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("liquidity_pools.id", ondelete="SET NULL"), nullable=True
    )
    bundled_launch: Mapped[bool | None] = mapped_column(Boolean, nullable=True)


class TokenPerformance(Base):
    """Time-series token market observations. Converted to a hypertable in migrations."""

    __tablename__ = "token_performance"
    __table_args__ = (
        Index("ix_token_performance_token_observed", "token_id", "observed_at"),
        Index(
            "ix_token_performance_token_price_observed",
            "token_id",
            "observed_at",
            postgresql_where="price_usd IS NOT NULL",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), primary_key=True, nullable=False
    )
    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=False
    )
    price_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 18), nullable=True)
    market_cap_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    fdv_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    liquidity_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    volume_60m_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
