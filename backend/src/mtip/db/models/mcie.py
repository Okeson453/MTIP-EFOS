"""MCIE discovery, security intelligence, and screening records."""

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


class McieScreeningConfig(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Persisted screening thresholds. Unverified checks never pass these gates."""

    __tablename__ = "mcie_screening_config"
    __table_args__ = (UniqueConstraint("profile", name="uq_mcie_screening_config_profile"),)

    profile: Mapped[str] = mapped_column(String(64), nullable=False, default="default")
    top10_holder_max_pct: Mapped[Decimal] = mapped_column(Numeric(8, 6), nullable=False)
    min_volume_60m_usd: Mapped[Decimal] = mapped_column(Numeric(38, 8), nullable=False)
    require_mint_revoked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    require_freeze_revoked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    require_lp_lock_or_burn: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    require_developer_check: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    require_bundled_evaluation: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class TokenIntelligenceReport(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Latest complete MCIE intelligence record for a token."""

    __tablename__ = "token_intelligence_reports"
    __table_args__ = (
        UniqueConstraint("token_id", name="uq_token_intelligence_reports_token_id"),
        CheckConstraint(
            "verdict IN ('pass', 'reject', 'quarantine')",
            name="verdict",
        ),
        Index("ix_token_intelligence_reports_opportunity_status", "opportunity_status"),
        Index("ix_token_intelligence_reports_assessed_at", "assessed_at"),
    )

    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chain_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("chains.id", ondelete="RESTRICT"), nullable=False
    )
    assessed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    verdict: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    market_cap_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    fdv_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    liquidity_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    volume_60m_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    holder_distribution: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    security_assessment: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    developer_reputation: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict
    )
    screening: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    discovery: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    wallet_activity: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    risk_classification: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown")
    opportunity_score: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    opportunity_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unscored")
    opportunity_detail: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    opportunity_scored_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class DiscoverySignal(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Idempotent discovery observation produced from live ingested or provider data."""

    __tablename__ = "discovery_signals"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_discovery_signals_idempotency_key"),
    )

    token_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=True, index=True
    )
    chain_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("chains.id", ondelete="RESTRICT"), nullable=False
    )
    signal_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    severity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
