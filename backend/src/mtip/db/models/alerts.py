"""AAL event history, delivery attempts, and scheduled reports."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from mtip.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class AalEvent(Base):
    """Centralised AAL event history. Hypertable partitioned on occurred_at."""

    __tablename__ = "aal_events"
    __table_args__ = (
        CheckConstraint(
            "category IN ('security', 'trading', 'agent', 'risk', 'transaction', 'system')",
            name="category",
        ),
        CheckConstraint(
            "severity IN ('info', 'warning', 'critical')",
            name="severity",
        ),
        Index("ix_aal_events_category_occurred", "category", "occurred_at"),
        Index("ix_aal_events_alert_id", "alert_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), primary_key=True, nullable=False
    )
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    body: Mapped[str] = mapped_column(String(4096), nullable=False)
    alert_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("notifications.id", ondelete="SET NULL"),
        nullable=True,
    )
    result_label: Mapped[str | None] = mapped_column(String(16), nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    correlation_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)


class AalDeliveryAttempt(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One notification delivery attempt. Sent receipts require a provider id."""

    __tablename__ = "aal_delivery_attempts"
    __table_args__ = (
        CheckConstraint(
            "channel IN ('dashboard', 'telegram', 'websocket', 'email')",
            name="channel",
        ),
        CheckConstraint(
            "status IN ('pending', 'sent', 'failed', 'unconfigured', 'skipped')",
            name="status",
        ),
        Index("ix_aal_delivery_attempts_notification", "notification_id", "attempted_at"),
    )

    notification_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("notifications.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    channel: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    attempt_no: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    error: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    provider_message_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    attempted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AalReport(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Persisted daily performance or weekly strategy report."""

    __tablename__ = "aal_reports"
    __table_args__ = (
        UniqueConstraint("kind", "period_start", name="uq_aal_reports_kind_period_start"),
        CheckConstraint(
            "kind IN ('daily_performance', 'weekly_strategy')",
            name="kind",
        ),
    )

    kind: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    sample_state: Mapped[str] = mapped_column(String(32), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
