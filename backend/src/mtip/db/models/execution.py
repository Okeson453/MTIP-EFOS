"""MLE execution attempts, chain readiness, and EVM nonce ledger."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from mtip.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class ExecutionAttempt(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One quote, simulation, sign, broadcast, confirm, or recovery step."""

    __tablename__ = "execution_attempts"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_execution_attempts_idempotency_key"),
        CheckConstraint(
            "stage IN ('quote', 'simulate', 'sign', 'broadcast', 'confirm', 'recover', 'gate')",
            name="stage",
        ),
        CheckConstraint(
            "status IN ('succeeded', 'failed', 'blocked', 'skipped')",
            name="status",
        ),
        CheckConstraint(
            "result_label IN ('live', 'paper', 'blocked')",
            name="result_label",
        ),
    )

    order_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("orders.id", ondelete="SET NULL"), nullable=True, index=True
    )
    proposal_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("trade_proposals.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    chain_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("chains.id", ondelete="SET NULL"), nullable=True
    )
    stage: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    reason: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    result_label: Mapped[str] = mapped_column(String(16), nullable=False, default="blocked")
    broadcast: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class ExecutionChainStatus(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Latest per-chain execution capability. Unsupported chains stay not ready."""

    __tablename__ = "execution_chain_status"
    __table_args__ = (UniqueConstraint("chain_slug", name="uq_execution_chain_status_chain_slug"),)

    chain_slug: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    family: Mapped[str] = mapped_column(String(16), nullable=False)
    rpc_ok: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    quote_ready: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    simulation_ready: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    signing_ready: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    broadcast_allowed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    execution_supported: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    reason: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ChainNonce(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """EVM nonce ledger. A reserved nonce is never reused for a different order."""

    __tablename__ = "chain_nonces"
    __table_args__ = (
        UniqueConstraint("chain_id", "address", name="uq_chain_nonces_chain_address"),
    )

    chain_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("chains.id", ondelete="RESTRICT"), nullable=False
    )
    address: Mapped[str] = mapped_column(String(128), nullable=False)
    next_nonce: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    observed_nonce: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    last_reserved_nonce: Mapped[int | None] = mapped_column(BigInteger, nullable=True)


class ChainNonceReservation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One reserved nonce per proposal step. Unique per chain account nonce."""

    __tablename__ = "chain_nonce_reservations"
    __table_args__ = (
        Index(
            "uq_chain_nonce_reservations_active_nonce",
            "chain_id",
            "address",
            "nonce",
            unique=True,
            postgresql_where=text("status IN ('reserved', 'submitted')"),
        ),
        UniqueConstraint("proposal_key", name="uq_chain_nonce_reservations_proposal_key"),
        CheckConstraint(
            "status IN ('reserved', 'submitted', 'confirmed', 'released', 'replaced', 'dropped')",
            name="status",
        ),
    )

    chain_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("chains.id", ondelete="RESTRICT"), nullable=False
    )
    address: Mapped[str] = mapped_column(String(128), nullable=False)
    nonce: Mapped[int] = mapped_column(BigInteger, nullable=False)
    proposal_key: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="reserved")
    tx_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
