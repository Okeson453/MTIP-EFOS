"""Phase 9 HRE replay, backtests, paper accounts, and shadow portfolios.

Revision ID: 0009_phase9_hre
Revises: 0008_phase8_rme
Create Date: 2026-12-24
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect
from sqlalchemy.dialects import postgresql

revision: str = "0009_phase9_hre"
down_revision: Union[str, None] = "0008_phase8_rme"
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


def _jsonb(name: str) -> sa.Column:
    return sa.Column(
        name,
        postgresql.JSONB(astext_type=sa.Text()),
        nullable=False,
        server_default=sa.text("'{}'::jsonb"),
    )


def _timestamps() -> tuple[sa.Column, sa.Column]:
    return (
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
    )


def upgrade() -> None:
    if _has_table("historical_backtests"):
        op.alter_column(
            "historical_backtests",
            "strategy_id",
            existing_type=postgresql.UUID(),
            nullable=True,
        )
        _add_column(
            "historical_backtests",
            sa.Column("kind", sa.String(length=32), nullable=False, server_default="strategy"),
        )
        _add_column("historical_backtests", _jsonb("coverage"))
        _add_column(
            "historical_backtests",
            sa.Column(
                "result_label", sa.String(length=16), nullable=False, server_default="simulated"
            ),
        )
        checks = {
            item["name"] for item in _inspector().get_check_constraints("historical_backtests")
        }
        if "ck_historical_backtests_kind" not in checks:
            op.create_check_constraint(
                "ck_historical_backtests_kind",
                "historical_backtests",
                "kind IN ('strategy', 'wallet_follow', 'walk_forward', 'monte_carlo', 'regime')",
            )

    if _has_table("paper_trades"):
        _add_column(
            "paper_trades",
            sa.Column("status", sa.String(length=16), nullable=False, server_default="filled"),
        )
        _add_column("paper_trades", sa.Column("delay_ms", sa.Integer(), nullable=True))
        _add_column(
            "paper_trades", sa.Column("failure_reason", sa.String(length=255), nullable=True)
        )
        _add_column(
            "paper_trades",
            sa.Column("result_label", sa.String(length=16), nullable=False, server_default="paper"),
        )
        checks = {item["name"] for item in _inspector().get_check_constraints("paper_trades")}
        if "ck_paper_trades_status" not in checks:
            op.create_check_constraint(
                "ck_paper_trades_status",
                "paper_trades",
                "status IN ('pending', 'filled', 'failed')",
            )

    if not _has_table("replay_runs"):
        created_at, updated_at = _timestamps()
        op.create_table(
            "replay_runs",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            created_at,
            updated_at,
            sa.Column("status", sa.String(length=32), nullable=False, server_default="queued"),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
            _jsonb("coverage"),
            _jsonb("summary"),
            sa.Column(
                "result_label", sa.String(length=16), nullable=False, server_default="simulated"
            ),
            sa.CheckConstraint(
                "status IN ('queued', 'running', 'succeeded', 'failed', 'insufficient_coverage')",
                name="ck_replay_runs_status",
            ),
        )

    if not _has_table("paper_accounts"):
        created_at, updated_at = _timestamps()
        op.create_table(
            "paper_accounts",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            created_at,
            updated_at,
            sa.Column("profile", sa.String(length=64), nullable=False),
            sa.Column("mode", sa.String(length=8), nullable=False, server_default="paper"),
            sa.Column("cash_usd", sa.Numeric(38, 8), nullable=True),
            sa.Column("equity_usd", sa.Numeric(38, 8), nullable=True),
            sa.Column("realized_pnl_usd", sa.Numeric(38, 8), nullable=True),
            sa.Column(
                "capital_source",
                sa.String(length=64),
                nullable=False,
                server_default="unconfigured",
            ),
            sa.Column("result_label", sa.String(length=16), nullable=False, server_default="paper"),
            sa.Column("as_of", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("profile", name="uq_paper_accounts_profile"),
            sa.CheckConstraint("mode = 'paper'", name="ck_paper_accounts_paper_mode_only"),
        )

    if not _has_table("shadow_portfolios"):
        created_at, updated_at = _timestamps()
        op.create_table(
            "shadow_portfolios",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            created_at,
            updated_at,
            sa.Column("profile", sa.String(length=64), nullable=False),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="idle"),
            sa.Column("qualified_wallets", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("cash_usd", sa.Numeric(38, 8), nullable=True),
            sa.Column("equity_usd", sa.Numeric(38, 8), nullable=True),
            sa.Column("simulated_pnl_usd", sa.Numeric(38, 8), nullable=True),
            sa.Column(
                "result_label", sa.String(length=16), nullable=False, server_default="shadow"
            ),
            _jsonb("detail"),
            sa.Column("as_of", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("profile", name="uq_shadow_portfolios_profile"),
        )

    if not _has_table("shadow_trades"):
        created_at, updated_at = _timestamps()
        op.create_table(
            "shadow_trades",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            created_at,
            updated_at,
            sa.Column("wallet_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("token_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("side", sa.String(length=8), nullable=False),
            sa.Column("status", sa.String(length=16), nullable=False),
            sa.Column("quantity", sa.Numeric(78, 18), nullable=True),
            sa.Column("simulated_fill_price_usd", sa.Numeric(38, 18), nullable=True),
            sa.Column("fees_usd", sa.Numeric(38, 8), nullable=True),
            sa.Column("slippage_bps", sa.Numeric(12, 4), nullable=True),
            sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("reason", sa.String(length=255), nullable=True),
            sa.Column(
                "result_label", sa.String(length=16), nullable=False, server_default="shadow"
            ),
            sa.ForeignKeyConstraint(["wallet_id"], ["wallets.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["token_id"], ["tokens.id"], ondelete="RESTRICT"),
            sa.CheckConstraint("side IN ('buy', 'sell')", name="ck_shadow_trades_side"),
            sa.CheckConstraint(
                "status IN ('filled', 'failed', 'skipped')",
                name="ck_shadow_trades_status",
            ),
        )
        if not _has_index("shadow_trades", "ix_shadow_trades_token_id"):
            op.create_index("ix_shadow_trades_token_id", "shadow_trades", ["token_id"])


def downgrade() -> None:
    if _has_table("shadow_trades"):
        op.drop_table("shadow_trades")
    if _has_table("shadow_portfolios"):
        op.drop_table("shadow_portfolios")
    if _has_table("paper_accounts"):
        op.drop_table("paper_accounts")
    if _has_table("replay_runs"):
        op.drop_table("replay_runs")
    if _has_table("paper_trades"):
        checks = {item["name"] for item in _inspector().get_check_constraints("paper_trades")}
        if "ck_paper_trades_status" in checks:
            op.drop_constraint(op.f("ck_paper_trades_status"), "paper_trades", type_="check")
        _drop_column("paper_trades", "result_label")
        _drop_column("paper_trades", "failure_reason")
        _drop_column("paper_trades", "delay_ms")
        _drop_column("paper_trades", "status")
    if _has_table("historical_backtests"):
        checks = {
            item["name"] for item in _inspector().get_check_constraints("historical_backtests")
        }
        if "ck_historical_backtests_kind" in checks:
            op.drop_constraint(
                op.f("ck_historical_backtests_kind"), "historical_backtests", type_="check"
            )
        _drop_column("historical_backtests", "result_label")
        _drop_column("historical_backtests", "coverage")
        _drop_column("historical_backtests", "kind")
        op.alter_column(
            "historical_backtests",
            "strategy_id",
            existing_type=postgresql.UUID(),
            nullable=False,
        )
