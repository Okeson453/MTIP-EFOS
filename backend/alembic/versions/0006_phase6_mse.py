"""Phase 6 MSE strategies, regime snapshots, and opportunity scores.

Revision ID: 0006_phase6_mse
Revises: 0005_phase5_wie
Create Date: 2026-12-24
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect
from sqlalchemy.dialects import postgresql

revision: str = "0006_phase6_mse"
down_revision: Union[str, None] = "0005_phase5_wie"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _inspector():
    return inspect(op.get_bind())


def _has_table(name: str) -> bool:
    return _inspector().has_table(name)


def _has_column(table: str, column: str) -> bool:
    return column in {item["name"] for item in _inspector().get_columns(table)}


def _has_index(table: str, name: str) -> bool:
    return name in {item["name"] for item in _inspector().get_indexes(table)}


def _add_column(table: str, column: sa.Column) -> None:
    if _has_table(table) and not _has_column(table, column.name):
        op.add_column(table, column)


def _drop_column(table: str, column: str) -> None:
    if _has_table(table) and _has_column(table, column):
        op.drop_column(table, column)


def _jsonb(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(
        name,
        postgresql.JSONB(astext_type=sa.Text()),
        nullable=nullable,
        server_default=sa.text("'{}'::jsonb"),
    )


def upgrade() -> None:
    _add_column(
        "trading_strategies",
        sa.Column("confidence_score", sa.Numeric(6, 4), nullable=True),
    )
    _add_column(
        "trading_strategies",
        sa.Column(
            "market_regime",
            sa.String(length=32),
            nullable=False,
            server_default="unknown",
        ),
    )
    _add_column("trading_strategies", _jsonb("performance_history"))
    _add_column(
        "trading_strategies",
        sa.Column(
            "evaluation_state",
            sa.String(length=32),
            nullable=False,
            server_default="insufficient_sample",
        ),
    )
    _add_column("trading_strategies", sa.Column("comparison_rank", sa.Integer(), nullable=True))
    _add_column(
        "trading_strategies",
        sa.Column("last_evaluated_at", sa.DateTime(timezone=True), nullable=True),
    )

    _add_column(
        "token_intelligence_reports",
        sa.Column("opportunity_score", sa.Numeric(6, 4), nullable=True),
    )
    _add_column(
        "token_intelligence_reports",
        sa.Column(
            "opportunity_status",
            sa.String(length=32),
            nullable=False,
            server_default="unscored",
        ),
    )
    _add_column("token_intelligence_reports", _jsonb("opportunity_detail"))
    _add_column(
        "token_intelligence_reports",
        sa.Column("opportunity_scored_at", sa.DateTime(timezone=True), nullable=True),
    )

    if not _has_table("market_regime_snapshots"):
        op.create_table(
            "market_regime_snapshots",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column("observed_at", sa.DateTime(timezone=True), primary_key=True, nullable=False),
            sa.Column("chain_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("regime", sa.String(length=32), nullable=False),
            sa.Column("confidence", sa.Numeric(6, 4), nullable=True),
            sa.Column(
                "detail",
                postgresql.JSONB(astext_type=sa.Text()),
                nullable=False,
                server_default=sa.text("'{}'::jsonb"),
            ),
            sa.Column("source", sa.String(length=64), nullable=False, server_default="mse"),
            sa.ForeignKeyConstraint(["chain_id"], ["chains.id"], ondelete="RESTRICT"),
        )
        op.create_index(
            "ix_market_regime_snapshots_chain_observed",
            "market_regime_snapshots",
            ["chain_id", "observed_at"],
        )
    op.execute(
        "SELECT create_hypertable('market_regime_snapshots', 'observed_at', "
        "if_not_exists => TRUE, migrate_data => TRUE)"
    )
    op.execute(
        "SELECT add_retention_policy('market_regime_snapshots', INTERVAL '365 days', "
        "if_not_exists => TRUE)"
    )

    if not _has_table("opportunity_score_history"):
        op.create_table(
            "opportunity_score_history",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column("scored_at", sa.DateTime(timezone=True), primary_key=True, nullable=False),
            sa.Column("token_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("chain_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("score", sa.Numeric(6, 4), nullable=True),
            sa.Column("status", sa.String(length=32), nullable=False),
            sa.Column(
                "detail",
                postgresql.JSONB(astext_type=sa.Text()),
                nullable=False,
                server_default=sa.text("'{}'::jsonb"),
            ),
            sa.ForeignKeyConstraint(["token_id"], ["tokens.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["chain_id"], ["chains.id"], ondelete="RESTRICT"),
        )
        op.create_index(
            "ix_opportunity_score_history_token_scored",
            "opportunity_score_history",
            ["token_id", "scored_at"],
        )
    op.execute(
        "SELECT create_hypertable('opportunity_score_history', 'scored_at', "
        "if_not_exists => TRUE, migrate_data => TRUE)"
    )
    op.execute(
        "SELECT add_retention_policy('opportunity_score_history', INTERVAL '365 days', "
        "if_not_exists => TRUE)"
    )


def downgrade() -> None:
    if _has_table("opportunity_score_history"):
        op.execute(
            "SELECT remove_retention_policy('opportunity_score_history', if_exists => TRUE)"
        )
        if _has_index(
            "opportunity_score_history", "ix_opportunity_score_history_token_scored"
        ):
            op.drop_index(
                "ix_opportunity_score_history_token_scored",
                table_name="opportunity_score_history",
            )
        op.drop_table("opportunity_score_history")
    if _has_table("market_regime_snapshots"):
        op.execute(
            "SELECT remove_retention_policy('market_regime_snapshots', if_exists => TRUE)"
        )
        if _has_index("market_regime_snapshots", "ix_market_regime_snapshots_chain_observed"):
            op.drop_index(
                "ix_market_regime_snapshots_chain_observed",
                table_name="market_regime_snapshots",
            )
        op.drop_table("market_regime_snapshots")
    _drop_column("token_intelligence_reports", "opportunity_scored_at")
    _drop_column("token_intelligence_reports", "opportunity_detail")
    _drop_column("token_intelligence_reports", "opportunity_status")
    _drop_column("token_intelligence_reports", "opportunity_score")
    _drop_column("trading_strategies", "last_evaluated_at")
    _drop_column("trading_strategies", "comparison_rank")
    _drop_column("trading_strategies", "evaluation_state")
    _drop_column("trading_strategies", "performance_history")
    _drop_column("trading_strategies", "market_regime")
    _drop_column("trading_strategies", "confidence_score")
