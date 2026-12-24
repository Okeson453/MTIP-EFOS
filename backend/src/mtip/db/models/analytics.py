"""TAE snapshots, rollups, and attribution. Books never mix."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, Index, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from mtip.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class TaeSnapshot(Base):
    """Point-in-time analytics snapshot. Hypertable partitioned on as_of."""

    __tablename__ = "tae_snapshots"
    __table_args__ = (
        CheckConstraint(
            "book IN ('live', 'paper', 'shadow', 'simulated')",
            name="book",
        ),
        Index("ix_tae_snapshots_book_as_of", "book", "as_of"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    as_of: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), primary_key=True, nullable=False
    )
    book: Mapped[str] = mapped_column(String(16), nullable=False)
    result_label: Mapped[str] = mapped_column(String(16), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class TaeRollup(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Latest performance rollup for one analytics book."""

    __tablename__ = "tae_rollups"
    __table_args__ = (
        UniqueConstraint("book", name="uq_tae_rollups_book"),
        CheckConstraint(
            "book IN ('live', 'paper', 'shadow', 'simulated')",
            name="book",
        ),
    )

    book: Mapped[str] = mapped_column(String(16), nullable=False)
    result_label: Mapped[str] = mapped_column(String(16), nullable=False)
    sample_state: Mapped[str] = mapped_column(String(32), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class TaeAttribution(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Latest attribution row for strategy, wallet, chain, or agent."""

    __tablename__ = "tae_attribution"
    __table_args__ = (
        UniqueConstraint("book", "dimension", "key", name="uq_tae_attribution_book_dimension_key"),
        CheckConstraint(
            "book IN ('live', 'paper', 'shadow', 'simulated')",
            name="book",
        ),
        CheckConstraint(
            "dimension IN ('strategy', 'wallet', 'chain', 'agent')",
            name="dimension",
        ),
        Index("ix_tae_attribution_book_dimension", "book", "dimension"),
    )

    book: Mapped[str] = mapped_column(String(16), nullable=False)
    dimension: Mapped[str] = mapped_column(String(16), nullable=False)
    key: Mapped[str] = mapped_column(String(128), nullable=False)
    result_label: Mapped[str] = mapped_column(String(16), nullable=False)
    sample_state: Mapped[str] = mapped_column(String(32), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
