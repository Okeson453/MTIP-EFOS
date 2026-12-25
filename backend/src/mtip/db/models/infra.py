"""Infrastructure tables: outbox, idempotency, ledger keys, signer refs."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from mtip.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class ProcessedEvent(Base):
    """Idempotency ledger for consumed events."""

    __tablename__ = "processed_events"
    __table_args__ = (Index("ix_processed_events_processed_at", "processed_at"),)

    idempotency_key: Mapped[str] = mapped_column(String(128), primary_key=True)
    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    consumer: Mapped[str] = mapped_column(String(64), nullable=False)
    processed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class OutboxEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Transactional outbox for reliable event publication."""

    __tablename__ = "outbox_events"
    __table_args__ = (UniqueConstraint("idempotency_key", name="uq_outbox_events_idempotency_key"),)

    event_type: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    correlation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending", index=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_error: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class TransactionLedgerKey(Base):
    """Canonical uniqueness for the transaction ledger, independent of hypertable time keys."""

    __tablename__ = "transaction_ledger_keys"
    __table_args__ = (
        UniqueConstraint("chain_id", "tx_hash", name="uq_transaction_ledger_keys_chain_tx"),
    )

    chain_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("chains.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    tx_hash: Mapped[str] = mapped_column(String(128), primary_key=True)
    transaction_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    block_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class SigningKeyRef(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Public metadata for isolated signer keys. Never stores private material."""

    __tablename__ = "signing_key_refs"
    __table_args__ = (
        UniqueConstraint("chain_id", "public_address", name="uq_signing_key_refs_chain_address"),
    )

    chain_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("chains.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    key_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    public_address: Mapped[str] = mapped_column(String(128), nullable=False)
    purpose: Mapped[str] = mapped_column(String(32), nullable=False, default="trading")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="inactive")
