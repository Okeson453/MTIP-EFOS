"""Phase 3 MCIE intelligence, discovery, and screening tables.

Revision ID: 0003_phase3_mcie
Revises: 0002_phase2_ingestion
Create Date: 2026-12-24
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect
from sqlalchemy.dialects import postgresql

revision: str = "0003_phase3_mcie"
down_revision: Union[str, None] = "0002_phase2_ingestion"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    return inspect(op.get_bind()).has_table(name)


def upgrade() -> None:
    if (
        _has_table("mcie_screening_config")
        and _has_table("token_intelligence_reports")
        and _has_table("discovery_signals")
    ):
        return
    op.create_table(
        "mcie_screening_config",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("profile", sa.String(length=64), nullable=False),
        sa.Column("top10_holder_max_pct", sa.Numeric(8, 6), nullable=False),
        sa.Column("min_volume_60m_usd", sa.Numeric(38, 8), nullable=False),
        sa.Column("require_mint_revoked", sa.Boolean(), nullable=False),
        sa.Column("require_freeze_revoked", sa.Boolean(), nullable=False),
        sa.Column("require_lp_lock_or_burn", sa.Boolean(), nullable=False),
        sa.Column("require_developer_check", sa.Boolean(), nullable=False),
        sa.Column("require_bundled_evaluation", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint("profile", name="uq_mcie_screening_config_profile"),
    )

    op.create_table(
        "token_intelligence_reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("token_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("chain_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("assessed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("verdict", sa.String(length=16), nullable=False),
        sa.Column("market_cap_usd", sa.Numeric(38, 8), nullable=True),
        sa.Column("fdv_usd", sa.Numeric(38, 8), nullable=True),
        sa.Column("liquidity_usd", sa.Numeric(38, 8), nullable=True),
        sa.Column("volume_60m_usd", sa.Numeric(38, 8), nullable=True),
        sa.Column("holder_distribution", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("security_assessment", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("developer_reputation", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("screening", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("discovery", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("wallet_activity", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("risk_classification", sa.String(length=32), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["token_id"], ["tokens.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["chain_id"], ["chains.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("token_id", name="uq_token_intelligence_reports_token_id"),
        sa.CheckConstraint(
            "verdict IN ('pass', 'reject', 'quarantine')",
            name="ck_token_intelligence_reports_verdict",
        ),
    )
    op.create_index(
        "ix_token_intelligence_reports_token_id", "token_intelligence_reports", ["token_id"]
    )
    op.create_index(
        "ix_token_intelligence_reports_verdict", "token_intelligence_reports", ["verdict"]
    )

    op.create_table(
        "discovery_signals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("token_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("chain_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("signal_type", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column("detail", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("severity", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["token_id"], ["tokens.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["chain_id"], ["chains.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("idempotency_key", name="uq_discovery_signals_idempotency_key"),
    )
    op.create_index("ix_discovery_signals_token_id", "discovery_signals", ["token_id"])
    op.create_index("ix_discovery_signals_signal_type", "discovery_signals", ["signal_type"])


def downgrade() -> None:
    if _has_table("discovery_signals"):
        op.drop_index("ix_discovery_signals_signal_type", table_name="discovery_signals")
        op.drop_index("ix_discovery_signals_token_id", table_name="discovery_signals")
        op.drop_table("discovery_signals")
    if _has_table("token_intelligence_reports"):
        op.drop_index(
            "ix_token_intelligence_reports_verdict", table_name="token_intelligence_reports"
        )
        op.drop_index(
            "ix_token_intelligence_reports_token_id", table_name="token_intelligence_reports"
        )
        op.drop_table("token_intelligence_reports")
    if _has_table("mcie_screening_config"):
        op.drop_table("mcie_screening_config")
