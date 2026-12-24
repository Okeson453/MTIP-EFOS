"""Phase 15 deployment, MFA, vault, DLQ, and reconciliation tables."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from mtip.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class MfaCredential(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Encrypted TOTP secret. Plaintext secrets are never persisted."""

    __tablename__ = "mfa_credentials"
    __table_args__ = (UniqueConstraint("user_id", name="uq_mfa_credentials_user_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    secret_encrypted: Mapped[str] = mapped_column(String(512), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class EncryptedSecret(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Owner-managed encrypted credential vault. Values are never returned."""

    __tablename__ = "encrypted_secrets"
    __table_args__ = (UniqueConstraint("name", name="uq_encrypted_secrets_name"),)

    name: Mapped[str] = mapped_column(String(64), nullable=False)
    ciphertext: Mapped[str] = mapped_column(String(4096), nullable=False)
    key_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    rotated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rotated_by: Mapped[str | None] = mapped_column(String(255), nullable=True)


class SecretRotationEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Secrets-rotation ledger. Secret values are never stored here."""

    __tablename__ = "secret_rotation_events"

    secret_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    key_version: Mapped[int] = mapped_column(Integer, nullable=False)
    rotated_by: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="rotated")
    detail: Mapped[str | None] = mapped_column(String(1024), nullable=True)


class DeploymentState(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Persisted live-deployment controls. Live broadcast is never implied."""

    __tablename__ = "deployment_state"
    __table_args__ = (
        UniqueConstraint("profile", name="uq_deployment_state_profile"),
        CheckConstraint(
            "withdrawals_allowed = false",
            name="withdrawals_restricted",
        ),
        CheckConstraint(
            "treasury_signing_allowed = false",
            name="treasury_signing_restricted",
        ),
    )

    profile: Mapped[str] = mapped_column(String(64), nullable=False, default="default")
    live_activation_confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    live_activation_confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    live_activation_confirmed_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    withdrawals_allowed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    treasury_signing_allowed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    treasury_separation_enforced: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )
    supported_chains: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    last_readiness: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    last_reconciled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class DeadLetterRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Persisted dead-letter events for inspection and replay."""

    __tablename__ = "dead_letter_records"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_dead_letter_records_idempotency_key"),
        CheckConstraint(
            "status IN ('pending', 'replayed', 'discarded')",
            name="status",
        ),
    )

    event_type: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    correlation_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    reason: Mapped[str] = mapped_column(String(1024), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending", index=True)
    replayed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ReconciliationRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Persisted transaction-reconciliation snapshots."""

    __tablename__ = "reconciliation_runs"

    live_orders: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    receipts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    balanced: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    mismatches: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    note: Mapped[str] = mapped_column(String(1024), nullable=False)
    ran_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
