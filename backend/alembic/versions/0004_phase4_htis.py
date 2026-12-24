"""Phase 4 HTIS wallet reconstruction, watchlists, and performance metrics.

Revision ID: 0004_phase4_htis
Revises: 0003_phase3_mcie
Create Date: 2026-12-24
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_phase4_htis"
down_revision: Union[str, None] = "0003_phase3_mcie"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "wallets",
        sa.Column("source", sa.String(length=32), nullable=False, server_default="discovered"),
    )
    op.add_column(
        "wallets",
        sa.Column(
            "tags",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "wallets",
        sa.Column("is_monitored", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "wallets",
        sa.Column(
            "reconstruction_status",
            sa.String(length=32),
            nullable=False,
            server_default="pending",
        ),
    )
    op.add_column(
        "wallets", sa.Column("last_reconstructed_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "wallets",
        sa.Column("data_complete", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "wallets",
        sa.Column(
            "classifications",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )

    op.add_column(
        "wallet_performance",
        sa.Column("average_winning_trade_usd", sa.Numeric(38, 8), nullable=True),
    )
    op.add_column(
        "wallet_performance",
        sa.Column("average_losing_trade_usd", sa.Numeric(38, 8), nullable=True),
    )
    op.add_column("wallet_performance", sa.Column("sharpe_ratio", sa.Numeric(18, 8), nullable=True))
    op.add_column(
        "wallet_performance", sa.Column("sortino_ratio", sa.Numeric(18, 8), nullable=True)
    )
    op.add_column(
        "wallet_performance", sa.Column("median_hold_seconds", sa.Numeric(18, 4), nullable=True)
    )
    op.add_column(
        "wallet_performance", sa.Column("early_entry_accuracy", sa.Numeric(8, 6), nullable=True)
    )
    op.add_column(
        "wallet_performance", sa.Column("exit_efficiency", sa.Numeric(8, 6), nullable=True)
    )
    op.add_column(
        "wallet_performance", sa.Column("consistency_score", sa.Numeric(8, 6), nullable=True)
    )
    op.add_column(
        "wallet_performance", sa.Column("unrealized_pnl_usd", sa.Numeric(38, 8), nullable=True)
    )
    op.add_column(
        "wallet_performance",
        sa.Column("profitable", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "wallet_performance",
        sa.Column(
            "classifications",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "wallet_performance",
        sa.Column(
            "completeness",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.add_column(
        "wallet_performance",
        sa.Column(
            "activity",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )

    op.create_table(
        "wallet_watchlists",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("description", sa.String(length=512), nullable=True),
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
        sa.UniqueConstraint("name", name="uq_wallet_watchlists_name"),
    )
    op.create_table(
        "wallet_watchlist_members",
        sa.Column("watchlist_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("wallet_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["watchlist_id"], ["wallet_watchlists.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["wallet_id"], ["wallets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("watchlist_id", "wallet_id"),
    )
    op.create_table(
        "htis_reconstruction_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("wallet_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "detail",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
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
        sa.ForeignKeyConstraint(["wallet_id"], ["wallets.id"], ondelete="CASCADE"),
    )
    op.create_index(
        "ix_htis_reconstruction_jobs_wallet_id", "htis_reconstruction_jobs", ["wallet_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_htis_reconstruction_jobs_wallet_id", table_name="htis_reconstruction_jobs")
    op.drop_table("htis_reconstruction_jobs")
    op.drop_table("wallet_watchlist_members")
    op.drop_table("wallet_watchlists")
    op.drop_column("wallet_performance", "activity")
    op.drop_column("wallet_performance", "completeness")
    op.drop_column("wallet_performance", "classifications")
    op.drop_column("wallet_performance", "profitable")
    op.drop_column("wallet_performance", "unrealized_pnl_usd")
    op.drop_column("wallet_performance", "consistency_score")
    op.drop_column("wallet_performance", "exit_efficiency")
    op.drop_column("wallet_performance", "early_entry_accuracy")
    op.drop_column("wallet_performance", "median_hold_seconds")
    op.drop_column("wallet_performance", "sortino_ratio")
    op.drop_column("wallet_performance", "sharpe_ratio")
    op.drop_column("wallet_performance", "average_losing_trade_usd")
    op.drop_column("wallet_performance", "average_winning_trade_usd")
    op.drop_column("wallets", "classifications")
    op.drop_column("wallets", "data_complete")
    op.drop_column("wallets", "last_reconstructed_at")
    op.drop_column("wallets", "reconstruction_status")
    op.drop_column("wallets", "is_monitored")
    op.drop_column("wallets", "tags")
    op.drop_column("wallets", "source")
