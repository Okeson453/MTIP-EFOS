"""Phase 4 HTIS wallet reconstruction, watchlists, and performance metrics.

Revision ID: 0004_phase4_htis
Revises: 0003_phase3_mcie
Create Date: 2026-12-24
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect
from sqlalchemy.dialects import postgresql

revision: str = "0004_phase4_htis"
down_revision: Union[str, None] = "0003_phase3_mcie"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _inspector():
    return inspect(op.get_bind())


def _has_table(name: str) -> bool:
    return _inspector().has_table(name)


def _has_column(table: str, column: str) -> bool:
    return column in {item["name"] for item in _inspector().get_columns(table)}


def _add_column(table: str, column: sa.Column) -> None:
    if not _has_column(table, column.name):
        op.add_column(table, column)


def _drop_column(table: str, column: str) -> None:
    if _has_table(table) and _has_column(table, column):
        op.drop_column(table, column)


def upgrade() -> None:
    _add_column(
        "wallets",
        sa.Column("source", sa.String(length=32), nullable=False, server_default="discovered"),
    )
    _add_column(
        "wallets",
        sa.Column(
            "tags",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    _add_column(
        "wallets",
        sa.Column("is_monitored", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    _add_column(
        "wallets",
        sa.Column(
            "reconstruction_status",
            sa.String(length=32),
            nullable=False,
            server_default="pending",
        ),
    )
    _add_column(
        "wallets", sa.Column("last_reconstructed_at", sa.DateTime(timezone=True), nullable=True)
    )
    _add_column(
        "wallets",
        sa.Column("data_complete", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    _add_column(
        "wallets",
        sa.Column(
            "classifications",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )

    _add_column(
        "wallet_performance",
        sa.Column("average_winning_trade_usd", sa.Numeric(38, 8), nullable=True),
    )
    _add_column(
        "wallet_performance",
        sa.Column("average_losing_trade_usd", sa.Numeric(38, 8), nullable=True),
    )
    _add_column("wallet_performance", sa.Column("sharpe_ratio", sa.Numeric(18, 8), nullable=True))
    _add_column("wallet_performance", sa.Column("sortino_ratio", sa.Numeric(18, 8), nullable=True))
    _add_column(
        "wallet_performance", sa.Column("median_hold_seconds", sa.Numeric(18, 4), nullable=True)
    )
    _add_column(
        "wallet_performance", sa.Column("early_entry_accuracy", sa.Numeric(8, 6), nullable=True)
    )
    _add_column("wallet_performance", sa.Column("exit_efficiency", sa.Numeric(8, 6), nullable=True))
    _add_column(
        "wallet_performance", sa.Column("consistency_score", sa.Numeric(8, 6), nullable=True)
    )
    _add_column(
        "wallet_performance", sa.Column("unrealized_pnl_usd", sa.Numeric(38, 8), nullable=True)
    )
    _add_column(
        "wallet_performance",
        sa.Column("profitable", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    _add_column(
        "wallet_performance",
        sa.Column(
            "classifications",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    _add_column(
        "wallet_performance",
        sa.Column(
            "completeness",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    _add_column(
        "wallet_performance",
        sa.Column(
            "activity",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )

    if not _has_table("wallet_watchlists"):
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
    if not _has_table("wallet_watchlist_members"):
        op.create_table(
            "wallet_watchlist_members",
            sa.Column("watchlist_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("wallet_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.ForeignKeyConstraint(["watchlist_id"], ["wallet_watchlists.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["wallet_id"], ["wallets.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("watchlist_id", "wallet_id"),
        )
    if not _has_table("htis_reconstruction_jobs"):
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
    if _has_table("htis_reconstruction_jobs"):
        op.drop_index(
            "ix_htis_reconstruction_jobs_wallet_id", table_name="htis_reconstruction_jobs"
        )
        op.drop_table("htis_reconstruction_jobs")
    if _has_table("wallet_watchlist_members"):
        op.drop_table("wallet_watchlist_members")
    if _has_table("wallet_watchlists"):
        op.drop_table("wallet_watchlists")
    for column in (
        "activity",
        "completeness",
        "classifications",
        "profitable",
        "unrealized_pnl_usd",
        "consistency_score",
        "exit_efficiency",
        "early_entry_accuracy",
        "median_hold_seconds",
        "sortino_ratio",
        "sharpe_ratio",
        "average_losing_trade_usd",
        "average_winning_trade_usd",
    ):
        _drop_column("wallet_performance", column)
    for column in (
        "classifications",
        "data_complete",
        "last_reconstructed_at",
        "reconstruction_status",
        "is_monitored",
        "tags",
        "source",
    ):
        _drop_column("wallets", column)
