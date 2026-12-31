"""Pump.fun intelligence tables. Missing chain fields stay null."""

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


class PumpfunToken(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "pumpfun_tokens"
    __table_args__ = (
        UniqueConstraint("mint", name="uq_pumpfun_tokens_mint"),
        CheckConstraint(
            "lifecycle IN ('discovered', 'bonding_curve', 'graduated', 'pumpswap', 'unknown')",
            name="lifecycle",
        ),
        Index("ix_pumpfun_tokens_lifecycle_seen", "lifecycle", "last_observed_at"),
    )

    token_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="SET NULL"), nullable=True
    )
    mint: Mapped[str] = mapped_column(String(128), nullable=False)
    creator_wallet: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    symbol: Mapped[str | None] = mapped_column(String(32), nullable=True)
    metadata_uri: Mapped[str | None] = mapped_column(String(512), nullable=True)
    create_signature: Mapped[str | None] = mapped_column(String(128), nullable=True)
    create_slot: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at_chain: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    bonding_curve: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    associated_bonding_curve: Mapped[str | None] = mapped_column(String(128), nullable=True)
    complete: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    lifecycle: Mapped[str] = mapped_column(String(32), nullable=False, default="discovered")
    pumpswap_pool: Mapped[str | None] = mapped_column(String(128), nullable=True)
    processing_status: Mapped[str] = mapped_column(String(32), nullable=False, default="observed")
    last_observed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    provenance: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class PumpfunBondingCurve(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "pumpfun_bonding_curves"
    __table_args__ = (
        UniqueConstraint("bonding_curve", name="uq_pumpfun_bonding_curves_address"),
        Index("ix_pumpfun_bonding_curves_mint", "mint"),
    )

    mint: Mapped[str] = mapped_column(String(128), nullable=False)
    bonding_curve: Mapped[str] = mapped_column(String(128), nullable=False)
    virtual_token_reserves: Mapped[Decimal | None] = mapped_column(Numeric(78, 0), nullable=True)
    virtual_sol_reserves: Mapped[Decimal | None] = mapped_column(Numeric(78, 0), nullable=True)
    real_token_reserves: Mapped[Decimal | None] = mapped_column(Numeric(78, 0), nullable=True)
    real_sol_reserves: Mapped[Decimal | None] = mapped_column(Numeric(78, 0), nullable=True)
    token_total_supply: Mapped[Decimal | None] = mapped_column(Numeric(78, 0), nullable=True)
    complete: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    progress: Mapped[Decimal | None] = mapped_column(Numeric(18, 8), nullable=True)
    price_sol: Mapped[Decimal | None] = mapped_column(Numeric(38, 18), nullable=True)
    creator_wallet: Mapped[str | None] = mapped_column(String(128), nullable=True)
    observed_slot: Mapped[int | None] = mapped_column(Integer, nullable=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    stale: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    provenance: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class PumpfunTrade(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "pumpfun_trades"
    __table_args__ = (
        UniqueConstraint("signature", "mint", "wallet", "side", name="uq_pumpfun_trades_event"),
        CheckConstraint("side IN ('buy', 'sell')", name="side"),
        CheckConstraint("status IN ('confirmed', 'failed')", name="status"),
        Index("ix_pumpfun_trades_mint_time", "mint", "block_time"),
    )

    signature: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    mint: Mapped[str] = mapped_column(String(128), nullable=False)
    wallet: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    side: Mapped[str] = mapped_column(String(8), nullable=False)
    token_amount: Mapped[Decimal | None] = mapped_column(Numeric(78, 0), nullable=True)
    sol_amount_lamports: Mapped[Decimal | None] = mapped_column(Numeric(78, 0), nullable=True)
    slot: Mapped[int | None] = mapped_column(Integer, nullable=True)
    block_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    fee_lamports: Mapped[int | None] = mapped_column(Integer, nullable=True)
    creator_trade: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    large_trade: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    provenance: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class PumpfunCreator(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "pumpfun_creators"
    __table_args__ = (UniqueConstraint("wallet", name="uq_pumpfun_creators_wallet"),)

    wallet: Mapped[str] = mapped_column(String(128), nullable=False)
    launch_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    graduated_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    related_wallet_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    assessment: Mapped[str] = mapped_column(String(32), nullable=False, default="observed")
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class PumpfunGraduation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "pumpfun_graduations"
    __table_args__ = (UniqueConstraint("mint", name="uq_pumpfun_graduations_mint"),)

    mint: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    signature: Mapped[str | None] = mapped_column(String(128), nullable=True)
    graduated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    destination_pool: Mapped[str | None] = mapped_column(String(128), nullable=True)
    pumpswap_available: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class PumpfunPool(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "pumpfun_pools"
    __table_args__ = (UniqueConstraint("pool_address", name="uq_pumpfun_pools_address"),)

    mint: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    pool_address: Mapped[str] = mapped_column(String(128), nullable=False)
    quote_mint: Mapped[str | None] = mapped_column(String(128), nullable=True)
    owner_program: Mapped[str | None] = mapped_column(String(128), nullable=True)
    base_reserve: Mapped[Decimal | None] = mapped_column(Numeric(78, 0), nullable=True)
    quote_reserve: Mapped[Decimal | None] = mapped_column(Numeric(78, 0), nullable=True)
    liquidity_note: Mapped[str | None] = mapped_column(String(128), nullable=True)
    verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    provenance: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class PumpfunEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "pumpfun_events"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_pumpfun_events_idempotency"),
        Index("ix_pumpfun_events_type_time", "event_type", "observed_at"),
    )

    idempotency_key: Mapped[str] = mapped_column(String(191), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    signature: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    mint: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    slot: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="processed")
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    error: Mapped[str | None] = mapped_column(String(256), nullable=True)
