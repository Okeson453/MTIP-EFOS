"""Phase 2 ingestion checkpoints and adapter health snapshots."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from mtip.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class IngestionCheckpoint(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Durable worker cursor so ingestion can resume after restart."""

    __tablename__ = "ingestion_checkpoints"
    __table_args__ = (
        UniqueConstraint("worker_name", "chain_slug", name="uq_ingestion_checkpoints_worker_chain"),
    )

    worker_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    chain_slug: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    cursor: Mapped[str] = mapped_column(String(128), nullable=False)
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AdapterHealthSnapshot(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Latest observed adapter/provider health. Not a substitute for live probes."""

    __tablename__ = "adapter_health_snapshots"
    __table_args__ = (
        UniqueConstraint("chain_slug", name="uq_adapter_health_snapshots_chain_slug"),
    )

    chain_slug: Mapped[str] = mapped_column(String(32), nullable=False)
    family: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    latest_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    market_data_reliable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
