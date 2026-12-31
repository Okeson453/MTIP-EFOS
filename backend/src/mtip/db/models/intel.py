"""EOIU Phase 2 intelligence tables. Rows exist only after observed evidence."""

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


class LaunchHuntCandidate(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Age-ranked launch candidate produced from persisted discovery records."""

    __tablename__ = "launch_hunt_candidates"
    __table_args__ = (
        UniqueConstraint("token_id", name="uq_launch_hunt_candidates_token_id"),
        Index("ix_launch_hunt_candidates_rank", "hunt_rank", "token_age_seconds"),
    )

    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=False
    )
    chain_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("chains.id", ondelete="RESTRICT"), nullable=False
    )
    launchpad: Mapped[str | None] = mapped_column(String(64), nullable=True)
    token_age_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    liquidity_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    hunt_rank: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="observed")
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class WalletIndependenceAssessment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Independence verdict for a wallet pair or candidate consensus set."""

    __tablename__ = "wallet_independence_assessments"
    __table_args__ = (
        UniqueConstraint(
            "left_wallet_id",
            "right_wallet_id",
            name="uq_wallet_independence_pair",
        ),
    )

    left_wallet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="CASCADE"), nullable=False
    )
    right_wallet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="CASCADE"), nullable=False
    )
    independent: Mapped[bool] = mapped_column(Boolean, nullable=False)
    reason: Mapped[str] = mapped_column(String(128), nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    assessed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class WalletConsensusSignal(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Independent profitable-wallet consensus. Investigation only; never an automatic trade."""

    __tablename__ = "wallet_consensus_signals"
    __table_args__ = (
        UniqueConstraint("token_id", name="uq_wallet_consensus_signals_token_id"),
        CheckConstraint(
            "action IN ('investigate', 'insufficient_independent_consensus')",
            name="action",
        ),
    )

    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=False
    )
    independent_wallet_count: Mapped[int] = mapped_column(Integer, nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    auto_trade: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    wallet_addresses: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class TokenHolderSnapshot(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Historical holder observation used for whale accumulation and distribution."""

    __tablename__ = "token_holder_snapshots"
    __table_args__ = (
        Index("ix_token_holder_snapshots_token_wallet_as_of", "token_id", "wallet_id", "as_of"),
    )

    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=False
    )
    wallet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="CASCADE"), nullable=False
    )
    balance: Mapped[Decimal] = mapped_column(Numeric(78, 0), nullable=False)
    share: Mapped[Decimal | None] = mapped_column(Numeric(18, 10), nullable=True)
    is_infrastructure: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class WhaleEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Large-holder accumulation, distribution, or concentration change."""

    __tablename__ = "whale_events"
    __table_args__ = (Index("ix_whale_events_token_observed", "token_id", "observed_at"),)

    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=False
    )
    wallet_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="SET NULL"), nullable=True
    )
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    share_before: Mapped[Decimal | None] = mapped_column(Numeric(18, 10), nullable=True)
    share_after: Mapped[Decimal | None] = mapped_column(Numeric(18, 10), nullable=True)
    conviction_score: Mapped[Decimal | None] = mapped_column(Numeric(8, 4), nullable=True)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class SocialSignal(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Attributable social or listing observation. Missing feeds never invent engagement."""

    __tablename__ = "social_signals"
    __table_args__ = (
        UniqueConstraint(
            "token_id",
            "platform",
            "url",
            name="uq_social_signals_token_platform_url",
        ),
        Index("ix_social_signals_observed", "observed_at"),
    )

    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=False
    )
    platform: Mapped[str] = mapped_column(String(32), nullable=False)
    url: Mapped[str] = mapped_column(String(512), nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    confidence: Mapped[Decimal] = mapped_column(Numeric(6, 4), nullable=False)
    attributable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class NarrativeAssessment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Narrative acceleration and saturation from persisted token and market records."""

    __tablename__ = "narrative_assessments"
    __table_args__ = (UniqueConstraint("narrative", name="uq_narrative_assessments_narrative"),)

    narrative: Mapped[str] = mapped_column(String(64), nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    recent_launch_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    prior_launch_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    acceleration_ratio: Mapped[Decimal | None] = mapped_column(Numeric(12, 6), nullable=True)
    saturation_ratio: Mapped[Decimal | None] = mapped_column(Numeric(8, 6), nullable=True)
    volume_usd: Mapped[Decimal | None] = mapped_column(Numeric(38, 8), nullable=True)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class SocialAuthenticityAssessment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Fail-closed authenticity verdict for a token's observed social and narrative evidence."""

    __tablename__ = "social_authenticity_assessments"
    __table_args__ = (
        UniqueConstraint("token_id", name="uq_social_authenticity_assessments_token_id"),
    )

    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=False
    )
    verdict: Mapped[str] = mapped_column(String(32), nullable=False)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    coordinated_promotion: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    artificial_activity: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    influencer_reliability: Mapped[str] = mapped_column(
        String(32), nullable=False, default="unavailable"
    )
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class MomentumForecast(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Calibrated early-momentum forecast. Live influence stays off until OOS validation."""

    __tablename__ = "momentum_forecasts"
    __table_args__ = (UniqueConstraint("token_id", name="uq_momentum_forecasts_token_id"),)

    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=False
    )
    direction: Mapped[str] = mapped_column(String(16), nullable=False)
    probability: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    calibrated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    validated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    influence_live: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class TokenLifecycleAssessment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Token lifecycle stage from age, price, volume, liquidity, and holder flow."""

    __tablename__ = "token_lifecycle_assessments"
    __table_args__ = (UniqueConstraint("token_id", name="uq_token_lifecycle_assessments_token_id"),)

    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=False
    )
    stage: Mapped[str] = mapped_column(String(32), nullable=False)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class WalletReliabilityScore(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Wallet reliability from reconstructed realized history. Incomplete history stays unscored."""

    __tablename__ = "wallet_reliability_scores"
    __table_args__ = (UniqueConstraint("wallet_id", name="uq_wallet_reliability_scores_wallet_id"),)

    wallet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("wallets.id", ondelete="CASCADE"), nullable=False
    )
    score: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    deterioration: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    regime: Mapped[str | None] = mapped_column(String(32), nullable=True)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ModelValidationRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Out-of-sample validation record. Look-ahead labels are never used as features."""

    __tablename__ = "model_validation_runs"

    model_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    sample_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    oos_hit_rate: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    baseline_hit_rate: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    validated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class OpportunityRanking(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Explainable ranked opportunity. Scores are never stored as profit probabilities."""

    __tablename__ = "opportunity_rankings"
    __table_args__ = (UniqueConstraint("token_id", name="uq_opportunity_rankings_token_id"),)

    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=False
    )
    chain_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("chains.id", ondelete="RESTRICT"), nullable=False
    )
    rank: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    score: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="blocked")
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    rejection_reasons: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CrossChainLink(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Observed cross-chain token or narrative correlation. Identity is not claimed."""

    __tablename__ = "cross_chain_links"
    __table_args__ = (
        UniqueConstraint(
            "left_token_id",
            "right_token_id",
            "link_type",
            name="uq_cross_chain_links_pair_type",
        ),
    )

    left_token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=False
    )
    right_token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=False
    )
    link_type: Mapped[str] = mapped_column(String(32), nullable=False)
    confidence: Mapped[Decimal] = mapped_column(Numeric(6, 4), nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AdversarialAssessment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Wash, artificial volume, sybil, and liquidity-manipulation verdicts."""

    __tablename__ = "adversarial_assessments"
    __table_args__ = (UniqueConstraint("token_id", name="uq_adversarial_assessments_token_id"),)

    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tokens.id", ondelete="CASCADE"), nullable=False
    )
    high_risk: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    wash_trading: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    artificial_volume: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    sybil_cluster: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    liquidity_manipulation: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    reasons: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class MevAssessment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Pre-sign execution protection record. High-risk transactions stay rejected."""

    __tablename__ = "mev_assessments"

    proposal_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("trade_proposals.id", ondelete="SET NULL"), nullable=True
    )
    chain_slug: Mapped[str] = mapped_column(String(32), nullable=False)
    allowed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    sandwich_risk: Mapped[str] = mapped_column(String(16), nullable=False, default="unverified")
    reasons: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
