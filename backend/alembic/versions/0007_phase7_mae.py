"""Phase 7 MAE agent provenance, heartbeats, and Grok intelligence cache.

Revision ID: 0007_phase7_mae
Revises: 0006_phase6_mse
Create Date: 2026-12-24
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect
from sqlalchemy.dialects import postgresql

revision: str = "0007_phase7_mae"
down_revision: Union[str, None] = "0006_phase6_mse"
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


def upgrade() -> None:
    _add_column(
        "agent_executions",
        sa.Column("token_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    _add_column("agent_executions", sa.Column("input_hash", sa.String(length=64), nullable=True))
    _add_column(
        "agent_executions",
        sa.Column("cache_hit", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    _add_column(
        "agent_executions",
        sa.Column("used_fallback", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    _add_column("agent_executions", _jsonb("provenance"))
    if _has_table("agent_executions") and not _has_index(
        "agent_executions", "ix_agent_executions_token_id"
    ):
        op.create_index("ix_agent_executions_token_id", "agent_executions", ["token_id"])
    if _has_table("agent_executions") and not _has_index(
        "agent_executions", "ix_agent_executions_input_hash"
    ):
        op.create_index("ix_agent_executions_input_hash", "agent_executions", ["input_hash"])

    _add_column(
        "agent_decisions",
        sa.Column("token_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    _add_column(
        "agent_decisions",
        sa.Column("correlation_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    _add_column("agent_decisions", _jsonb("provenance"))
    _add_column("agent_decisions", sa.Column("model_name", sa.String(length=64), nullable=True))
    _add_column("agent_decisions", sa.Column("prompt_tokens", sa.Integer(), nullable=True))
    _add_column("agent_decisions", sa.Column("completion_tokens", sa.Integer(), nullable=True))
    _add_column("agent_decisions", sa.Column("cost_usd", sa.Numeric(18, 8), nullable=True))
    if _has_table("agent_decisions") and not _has_index(
        "agent_decisions", "ix_agent_decisions_token_id"
    ):
        op.create_index("ix_agent_decisions_token_id", "agent_decisions", ["token_id"])
    if _has_table("agent_decisions") and not _has_index(
        "agent_decisions", "ix_agent_decisions_correlation_id"
    ):
        op.create_index(
            "ix_agent_decisions_correlation_id", "agent_decisions", ["correlation_id"]
        )

    if not _has_table("agent_heartbeats"):
        op.create_table(
            "agent_heartbeats",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column("agent_name", sa.String(length=16), nullable=False),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="idle"),
            sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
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
            sa.UniqueConstraint("agent_name", name="uq_agent_heartbeats_agent_name"),
        )

    if not _has_table("grok_intelligence_cache"):
        op.create_table(
            "grok_intelligence_cache",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column("cache_key", sa.String(length=128), nullable=False),
            sa.Column("agent_name", sa.String(length=16), nullable=False),
            sa.Column("token_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("input_hash", sa.String(length=64), nullable=False),
            sa.Column("model_name", sa.String(length=64), nullable=True),
            sa.Column(
                "response",
                postgresql.JSONB(astext_type=sa.Text()),
                nullable=False,
                server_default=sa.text("'{}'::jsonb"),
            ),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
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
            sa.UniqueConstraint("cache_key", name="uq_grok_intelligence_cache_cache_key"),
        )
        op.create_index(
            "ix_grok_intelligence_cache_agent_name",
            "grok_intelligence_cache",
            ["agent_name"],
        )
        op.create_index(
            "ix_grok_intelligence_cache_token_id",
            "grok_intelligence_cache",
            ["token_id"],
        )


def downgrade() -> None:
    if _has_table("grok_intelligence_cache"):
        for index_name in (
            "ix_grok_intelligence_cache_token_id",
            "ix_grok_intelligence_cache_agent_name",
        ):
            if _has_index("grok_intelligence_cache", index_name):
                op.drop_index(index_name, table_name="grok_intelligence_cache")
        op.drop_table("grok_intelligence_cache")
    if _has_table("agent_heartbeats"):
        op.drop_table("agent_heartbeats")
    if _has_table("agent_decisions"):
        if _has_index("agent_decisions", "ix_agent_decisions_correlation_id"):
            op.drop_index("ix_agent_decisions_correlation_id", table_name="agent_decisions")
        if _has_index("agent_decisions", "ix_agent_decisions_token_id"):
            op.drop_index("ix_agent_decisions_token_id", table_name="agent_decisions")
    _drop_column("agent_decisions", "cost_usd")
    _drop_column("agent_decisions", "completion_tokens")
    _drop_column("agent_decisions", "prompt_tokens")
    _drop_column("agent_decisions", "model_name")
    _drop_column("agent_decisions", "provenance")
    _drop_column("agent_decisions", "correlation_id")
    _drop_column("agent_decisions", "token_id")
    if _has_table("agent_executions"):
        if _has_index("agent_executions", "ix_agent_executions_input_hash"):
            op.drop_index("ix_agent_executions_input_hash", table_name="agent_executions")
        if _has_index("agent_executions", "ix_agent_executions_token_id"):
            op.drop_index("ix_agent_executions_token_id", table_name="agent_executions")
    _drop_column("agent_executions", "provenance")
    _drop_column("agent_executions", "used_fallback")
    _drop_column("agent_executions", "cache_hit")
    _drop_column("agent_executions", "input_hash")
    _drop_column("agent_executions", "token_id")
