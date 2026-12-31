"""Phase 8 normalized chain events, identity, opportunities, and readiness."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Boolean, DateTime, Index, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from mtip.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class NormalizedChainEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "normalized_chain_events"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_normalized_chain_events_idempotency"),
        Index("ix_normalized_chain_events_network_time", "network", "observed_at"),
    )

    idempotency_key: Mapped[str] = mapped_column(String(191), nullable=False)
    chain_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    network: Mapped[str] = mapped_column(String(32), nullable=False)
    tx_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    block_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)
    wallet_address: Mapped[str | None] = mapped_column(String(128), nullable=True)
    token_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    confirmation: Mapped[str] = mapped_column(String(32), nullable=False, default="unverified")
    chain_specific: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class TokenIdentityRelation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "token_identity_relations"
    __table_args__ = (
        UniqueConstraint(
            "left_chain",
            "left_address",
            "right_chain",
            "right_address",
            "relationship",
            name="uq_token_identity_relations_pair",
        ),
    )

    left_chain: Mapped[str] = mapped_column(String(32), nullable=False)
    left_address: Mapped[str] = mapped_column(String(128), nullable=False)
    right_chain: Mapped[str] = mapped_column(String(32), nullable=False)
    right_address: Mapped[str] = mapped_column(String(128), nullable=False)
    relationship: Mapped[str] = mapped_column(String(48), nullable=False)
    identity_claimed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CrossChainOpportunity(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "cross_chain_opportunities"
    __table_args__ = (Index("ix_cross_chain_opportunities_chain_time", "chain", "observed_at"),)

    chain: Mapped[str] = mapped_column(String(32), nullable=False)
    token: Mapped[str] = mapped_column(String(128), nullable=False)
    venue: Mapped[str | None] = mapped_column(String(64), nullable=True)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    realizable_arbitrage: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ChainExecutionReadiness(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "chain_execution_readiness"
    __table_args__ = (UniqueConstraint("chain", name="uq_chain_execution_readiness_chain"),)

    chain: Mapped[str] = mapped_column(String(32), nullable=False)
    ingestion: Mapped[str] = mapped_column(String(32), nullable=False)
    intelligence: Mapped[str] = mapped_column(String(32), nullable=False)
    security: Mapped[str] = mapped_column(String(32), nullable=False)
    simulation: Mapped[str] = mapped_column(String(32), nullable=False)
    execution: Mapped[str] = mapped_column(String(32), nullable=False)
    live_execution_authorized: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CrossChainWalletRelation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "cross_chain_wallet_relations"
    __table_args__ = (
        UniqueConstraint(
            "left_chain",
            "left_address",
            "right_chain",
            "right_address",
            "relationship",
            name="uq_cross_chain_wallet_relations_pair",
        ),
    )

    left_chain: Mapped[str] = mapped_column(String(32), nullable=False)
    left_address: Mapped[str] = mapped_column(String(128), nullable=False)
    right_chain: Mapped[str] = mapped_column(String(32), nullable=False)
    right_address: Mapped[str] = mapped_column(String(128), nullable=False)
    relationship: Mapped[str] = mapped_column(String(48), nullable=False)
    ownership_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    inferred: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ChainProviderHealth(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "chain_provider_health"
    __table_args__ = (Index("ix_chain_provider_health_chain_time", "chain", "observed_at"),)

    chain: Mapped[str] = mapped_column(String(32), nullable=False)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
