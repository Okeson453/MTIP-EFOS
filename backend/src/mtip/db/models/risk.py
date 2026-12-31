"""Risk assessments, stop events, operational mode, and signer ledgers."""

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
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from mtip.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class RiskAssessment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "risk_assessments"
    __table_args__ = (
        CheckConstraint(
            "decision IN ('approve', 'reject', 'suspend')",
            name="decision",
        ),
        CheckConstraint(
            "phase IN ('pre', 'during', 'post')",
            name="phase",
        ),
    )

    proposal_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("trade_proposals.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    token_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tokens.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    position_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("positions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    order_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    phase: Mapped[str] = mapped_column(String(16), nullable=False, default="pre")
    decision: Mapped[str] = mapped_column(String(16), nullable=False)
    reasons: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    limits_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    sized_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    assessed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    deterministic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class StopLossEvent(Base):
    """Stop-loss trigger history. Hypertable partitioned on triggered_at."""

    __tablename__ = "stop_loss_events"
    __table_args__ = (
        CheckConstraint(
            "status IN ('triggered', 'submitted', 'filled', 'failed')",
            name="status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    triggered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), primary_key=True, nullable=False
    )
    position_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("positions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    trigger_price_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 18), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class TrailingStopEvent(Base):
    """Trailing-stop history. Hypertable partitioned on occurred_at."""

    __tablename__ = "trailing_stop_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('activated', 'updated', 'triggered', 'failed')",
            name="event_type",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), primary_key=True, nullable=False
    )
    position_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("positions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    event_type: Mapped[str] = mapped_column(String(16), nullable=False)
    trail_pct: Mapped[Decimal | None] = mapped_column(Numeric(8, 6), nullable=True)
    high_water_mark_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 18), nullable=True)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class OperationalModeState(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Persisted operational mode. Live mode is never implied by process start."""

    __tablename__ = "operational_mode_state"
    __table_args__ = (
        UniqueConstraint("profile", name="uq_operational_mode_state_profile"),
        CheckConstraint(
            "mode IN ('paper', 'live', 'emergency_suspension')",
            name="mode",
        ),
        CheckConstraint(
            "previous_mode IS NULL OR previous_mode IN ('paper', 'live', 'emergency_suspension')",
            name="previous_mode",
        ),
        CheckConstraint(
            "emergency_policy IN ('hold', 'flatten')",
            name="emergency_policy",
        ),
    )

    profile: Mapped[str] = mapped_column(String(64), nullable=False, default="default")
    mode: Mapped[str] = mapped_column(String(32), nullable=False, default="paper")
    previous_mode: Mapped[str | None] = mapped_column(String(32), nullable=True)
    live_activated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    live_activated_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    emergency_triggered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    emergency_triggered_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    emergency_policy: Mapped[str] = mapped_column(String(16), nullable=False, default="hold")
    reason: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    emergency_scope: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)


class RiskConfig(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Owner-controlled deterministic risk limits. Agents cannot mutate these."""

    __tablename__ = "risk_config"
    __table_args__ = (UniqueConstraint("profile", name="uq_risk_config_profile"),)

    profile: Mapped[str] = mapped_column(String(64), nullable=False, default="default")
    max_position_pct: Mapped[Decimal] = mapped_column(Numeric(8, 6), nullable=False)
    initial_stop_loss_pct: Mapped[Decimal] = mapped_column(Numeric(8, 6), nullable=False)
    trailing_activation_pct: Mapped[Decimal] = mapped_column(Numeric(8, 6), nullable=False)
    trailing_stop_pct: Mapped[Decimal] = mapped_column(Numeric(8, 6), nullable=False)
    max_daily_loss_pct: Mapped[Decimal] = mapped_column(Numeric(8, 6), nullable=False)
    max_drawdown_pct: Mapped[Decimal] = mapped_column(Numeric(8, 6), nullable=False)
    max_slippage_bps: Mapped[int] = mapped_column(Integer, nullable=False)
    max_concurrent_positions: Mapped[int] = mapped_column(Integer, nullable=False)
    min_liquidity_usd: Mapped[Decimal] = mapped_column(Numeric(38, 8), nullable=False)
    max_chain_exposure_pct: Mapped[Decimal] = mapped_column(Numeric(8, 6), nullable=False)
    max_cluster_exposure_pct: Mapped[Decimal] = mapped_column(Numeric(8, 6), nullable=False)
    max_strategy_exposure_pct: Mapped[Decimal] = mapped_column(Numeric(8, 6), nullable=False)
    paper_capital_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    live_capital_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    emergency_policy: Mapped[str] = mapped_column(String(16), nullable=False, default="hold")
    order_failure_timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=120)


class RiskAuthorization(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """RME authorization record required before the isolated signer may sign."""

    __tablename__ = "risk_authorizations"
    __table_args__ = (
        UniqueConstraint("token", name="uq_risk_authorizations_token"),
        UniqueConstraint("idempotency_key", name="uq_risk_authorizations_idempotency_key"),
        CheckConstraint(
            "status IN ('issued', 'consumed', 'revoked', 'expired')",
            name="status",
        ),
    )

    proposal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("trade_proposals.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    assessment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("risk_assessments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token: Mapped[str] = mapped_column(String(128), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="issued", index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    chain_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("chains.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    chain_slug: Mapped[str | None] = mapped_column(String(32), nullable=True)
    wallet_address: Mapped[str | None] = mapped_column(String(128), nullable=True)
    key_reference: Mapped[str | None] = mapped_column(String(64), nullable=True)
    transaction_intent: Mapped[str | None] = mapped_column(String(32), nullable=True)
    side: Mapped[str | None] = mapped_column(String(8), nullable=True)
    max_notional_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    payload_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payload_step: Mapped[str | None] = mapped_column(String(16), nullable=True)
    token_ciphertext: Mapped[str | None] = mapped_column(String(512), nullable=True)


class RiskReservation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Atomic exposure reservation held while a proposal is in flight."""

    __tablename__ = "risk_reservations"
    __table_args__ = (
        UniqueConstraint("proposal_id", name="uq_risk_reservations_proposal_id"),
        CheckConstraint(
            "status IN ('active', 'released', 'converted', 'expired')",
            name="status",
        ),
        CheckConstraint("mode IN ('paper', 'live')", name="mode"),
    )

    proposal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("trade_proposals.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tokens.id", ondelete="RESTRICT"),
        nullable=False,
    )
    chain_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("chains.id", ondelete="SET NULL"),
        nullable=True,
    )
    mode: Mapped[str] = mapped_column(String(8), nullable=False)
    notional_usd: Mapped[Decimal] = mapped_column(Numeric(38, 8), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active", index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    release_reason: Mapped[str | None] = mapped_column(String(128), nullable=True)


class PortfolioEquitySnapshot(Base):
    """Timestamped book equity used for high-water-mark drawdown."""

    __tablename__ = "portfolio_equity_snapshots"
    __table_args__ = (
        CheckConstraint("mode IN ('paper', 'live')", name="mode"),
        UniqueConstraint("mode", "as_of", name="uq_portfolio_equity_snapshots_mode_as_of"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    mode: Mapped[str] = mapped_column(String(8), nullable=False)
    equity_usd: Mapped[Decimal] = mapped_column(Numeric(38, 8), nullable=False)
    high_water_mark_usd: Mapped[Decimal] = mapped_column(Numeric(38, 8), nullable=False)
    realized_pnl_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    unrealized_pnl_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    fees_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="ledger")


class SigningAttempt(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Idempotent signing ledger. Signatures are stored only after a real sign."""

    __tablename__ = "signing_attempts"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_signing_attempts_idempotency_key"),
        Index(
            "uq_signing_attempts_signed_nonce",
            "nonce",
            unique=True,
            postgresql_where=text("status = 'signed'"),
        ),
        CheckConstraint(
            "status IN ('rejected', 'signed', 'failed')",
            name="status",
        ),
    )

    authorization_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("risk_authorizations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    chain_slug: Mapped[str] = mapped_column(String(32), nullable=False)
    key_id: Mapped[str] = mapped_column(String(64), nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    nonce: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    signature: Mapped[str | None] = mapped_column(String(256), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    broadcast: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    proposal_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("trade_proposals.id", ondelete="SET NULL"),
        nullable=True,
    )
    simulation_result: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    tx_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)


class ExitOptimizationEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Auditable exit decision for one position. Missing prices stay unverified."""

    __tablename__ = "exit_optimization_events"

    position_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("positions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(78, 18), nullable=True)
    reasons: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CapitalAllocation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Position allocation linked to authorization and later reconciled exit."""

    __tablename__ = "capital_allocations"
    __table_args__ = (UniqueConstraint("position_id", name="uq_capital_allocations_position_id"),)

    position_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("positions.id", ondelete="CASCADE"), nullable=False
    )
    proposal_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trade_proposals.id", ondelete="SET NULL"), nullable=True
    )
    authorization_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("risk_authorizations.id", ondelete="SET NULL"),
        nullable=True,
    )
    allocated_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    recovered_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="open")
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
