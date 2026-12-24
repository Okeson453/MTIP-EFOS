"""Phase 8 RME operational mode, risk config, authorizations, and signing ledger.

Revision ID: 0008_phase8_rme
Revises: 0007_phase7_mae
Create Date: 2026-12-24
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect
from sqlalchemy.dialects import postgresql

revision: str = "0008_phase8_rme"
down_revision: Union[str, None] = "0007_phase7_mae"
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
    if _has_table("risk_assessments"):
        op.alter_column("risk_assessments", "proposal_id", existing_type=postgresql.UUID(), nullable=True)
        _add_column(
            "risk_assessments",
            sa.Column("token_id", postgresql.UUID(as_uuid=True), nullable=True),
        )
        _add_column(
            "risk_assessments",
            sa.Column("position_id", postgresql.UUID(as_uuid=True), nullable=True),
        )
        _add_column(
            "risk_assessments",
            sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=True),
        )
        _add_column(
            "risk_assessments",
            sa.Column("phase", sa.String(length=16), nullable=False, server_default="pre"),
        )
        _add_column(
            "risk_assessments",
            sa.Column("sized_usd", sa.Numeric(38, 8), nullable=True),
        )
        if not _has_index("risk_assessments", "ix_risk_assessments_token_id"):
            op.create_index("ix_risk_assessments_token_id", "risk_assessments", ["token_id"])
        if not _has_index("risk_assessments", "ix_risk_assessments_position_id"):
            op.create_index("ix_risk_assessments_position_id", "risk_assessments", ["position_id"])
        if not _has_index("risk_assessments", "ix_risk_assessments_order_id"):
            op.create_index("ix_risk_assessments_order_id", "risk_assessments", ["order_id"])
        bind = op.get_bind()
        inspector = inspect(bind)
        fks = {item["name"] for item in inspector.get_foreign_keys("risk_assessments")}
        if "fk_risk_assessments_token_id_tokens" not in fks:
            op.create_foreign_key(
                "fk_risk_assessments_token_id_tokens",
                "risk_assessments",
                "tokens",
                ["token_id"],
                ["id"],
                ondelete="SET NULL",
            )
        if "fk_risk_assessments_position_id_positions" not in fks:
            op.create_foreign_key(
                "fk_risk_assessments_position_id_positions",
                "risk_assessments",
                "positions",
                ["position_id"],
                ["id"],
                ondelete="SET NULL",
            )
        if "fk_risk_assessments_order_id_orders" not in fks:
            op.create_foreign_key(
                "fk_risk_assessments_order_id_orders",
                "risk_assessments",
                "orders",
                ["order_id"],
                ["id"],
                ondelete="SET NULL",
            )
        checks = {item["name"] for item in inspector.get_check_constraints("risk_assessments")}
        if "ck_risk_assessments_phase" not in checks:
            op.create_check_constraint(
                "ck_risk_assessments_phase",
                "risk_assessments",
                "phase IN ('pre', 'during', 'post')",
            )

    if not _has_table("operational_mode_state"):
        created_at, updated_at = _timestamps()
        op.create_table(
            "operational_mode_state",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            created_at,
            updated_at,
            sa.Column("profile", sa.String(length=64), nullable=False),
            sa.Column("mode", sa.String(length=32), nullable=False, server_default="paper"),
            sa.Column("previous_mode", sa.String(length=32), nullable=True),
            sa.Column("live_activated_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("live_activated_by", sa.String(length=255), nullable=True),
            sa.Column("emergency_triggered_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("emergency_triggered_by", sa.String(length=255), nullable=True),
            sa.Column(
                "emergency_policy", sa.String(length=16), nullable=False, server_default="hold"
            ),
            sa.Column("reason", sa.String(length=1024), nullable=True),
            sa.UniqueConstraint("profile", name="uq_operational_mode_state_profile"),
            sa.CheckConstraint(
                "mode IN ('paper', 'live', 'emergency_suspension')",
                name="ck_operational_mode_state_mode",
            ),
            sa.CheckConstraint(
                "previous_mode IS NULL OR previous_mode IN "
                "('paper', 'live', 'emergency_suspension')",
                name="ck_operational_mode_state_previous_mode",
            ),
            sa.CheckConstraint(
                "emergency_policy IN ('hold', 'flatten')",
                name="ck_operational_mode_state_emergency_policy",
            ),
        )

    if not _has_table("risk_config"):
        created_at, updated_at = _timestamps()
        op.create_table(
            "risk_config",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            created_at,
            updated_at,
            sa.Column("profile", sa.String(length=64), nullable=False),
            sa.Column("max_position_pct", sa.Numeric(8, 6), nullable=False),
            sa.Column("initial_stop_loss_pct", sa.Numeric(8, 6), nullable=False),
            sa.Column("trailing_activation_pct", sa.Numeric(8, 6), nullable=False),
            sa.Column("trailing_stop_pct", sa.Numeric(8, 6), nullable=False),
            sa.Column("max_daily_loss_pct", sa.Numeric(8, 6), nullable=False),
            sa.Column("max_drawdown_pct", sa.Numeric(8, 6), nullable=False),
            sa.Column("max_slippage_bps", sa.Integer(), nullable=False),
            sa.Column("max_concurrent_positions", sa.Integer(), nullable=False),
            sa.Column("min_liquidity_usd", sa.Numeric(38, 8), nullable=False),
            sa.Column("max_chain_exposure_pct", sa.Numeric(8, 6), nullable=False),
            sa.Column("max_cluster_exposure_pct", sa.Numeric(8, 6), nullable=False),
            sa.Column("max_strategy_exposure_pct", sa.Numeric(8, 6), nullable=False),
            sa.Column("paper_capital_usd", sa.Numeric(38, 8), nullable=True),
            sa.Column(
                "emergency_policy", sa.String(length=16), nullable=False, server_default="hold"
            ),
            sa.Column(
                "order_failure_timeout_seconds",
                sa.Integer(),
                nullable=False,
                server_default="120",
            ),
            sa.UniqueConstraint("profile", name="uq_risk_config_profile"),
        )

    if not _has_table("risk_authorizations"):
        created_at, updated_at = _timestamps()
        op.create_table(
            "risk_authorizations",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            created_at,
            updated_at,
            sa.Column("proposal_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("assessment_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("token", sa.String(length=128), nullable=False),
            sa.Column("idempotency_key", sa.String(length=128), nullable=False),
            sa.Column("status", sa.String(length=16), nullable=False, server_default="issued"),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(
                ["proposal_id"], ["trade_proposals.id"], ondelete="CASCADE"
            ),
            sa.ForeignKeyConstraint(
                ["assessment_id"], ["risk_assessments.id"], ondelete="CASCADE"
            ),
            sa.UniqueConstraint("token", name="uq_risk_authorizations_token"),
            sa.UniqueConstraint(
                "idempotency_key", name="uq_risk_authorizations_idempotency_key"
            ),
            sa.CheckConstraint(
                "status IN ('issued', 'consumed', 'revoked', 'expired')",
                name="ck_risk_authorizations_status",
            ),
        )
        op.create_index(
            "ix_risk_authorizations_proposal_id", "risk_authorizations", ["proposal_id"]
        )
        op.create_index(
            "ix_risk_authorizations_assessment_id", "risk_authorizations", ["assessment_id"]
        )
        op.create_index("ix_risk_authorizations_status", "risk_authorizations", ["status"])

    if not _has_table("signing_attempts"):
        created_at, updated_at = _timestamps()
        op.create_table(
            "signing_attempts",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            created_at,
            updated_at,
            sa.Column("authorization_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("chain_slug", sa.String(length=32), nullable=False),
            sa.Column("key_id", sa.String(length=64), nullable=False),
            sa.Column("payload_hash", sa.String(length=64), nullable=False),
            sa.Column("idempotency_key", sa.String(length=128), nullable=False),
            sa.Column("nonce", sa.String(length=128), nullable=False),
            sa.Column("status", sa.String(length=16), nullable=False),
            sa.Column("signature", sa.String(length=256), nullable=True),
            sa.Column("reason", sa.String(length=1024), nullable=True),
            sa.Column("broadcast", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.ForeignKeyConstraint(
                ["authorization_id"], ["risk_authorizations.id"], ondelete="SET NULL"
            ),
            sa.UniqueConstraint("idempotency_key", name="uq_signing_attempts_idempotency_key"),
            sa.CheckConstraint(
                "status IN ('rejected', 'signed', 'failed')",
                name="ck_signing_attempts_status",
            ),
        )
        op.create_index(
            "ix_signing_attempts_authorization_id", "signing_attempts", ["authorization_id"]
        )


def downgrade() -> None:
    if _has_table("signing_attempts"):
        if _has_index("signing_attempts", "ix_signing_attempts_authorization_id"):
            op.drop_index("ix_signing_attempts_authorization_id", table_name="signing_attempts")
        op.drop_table("signing_attempts")
    if _has_table("risk_authorizations"):
        for index_name in (
            "ix_risk_authorizations_status",
            "ix_risk_authorizations_assessment_id",
            "ix_risk_authorizations_proposal_id",
        ):
            if _has_index("risk_authorizations", index_name):
                op.drop_index(index_name, table_name="risk_authorizations")
        op.drop_table("risk_authorizations")
    if _has_table("risk_config"):
        op.drop_table("risk_config")
    if _has_table("operational_mode_state"):
        op.drop_table("operational_mode_state")
    if _has_table("risk_assessments"):
        bind = op.get_bind()
        inspector = inspect(bind)
        fks = {item["name"] for item in inspector.get_foreign_keys("risk_assessments")}
        for fk_name in (
            "fk_risk_assessments_order_id_orders",
            "fk_risk_assessments_position_id_positions",
            "fk_risk_assessments_token_id_tokens",
        ):
            if fk_name in fks:
                op.drop_constraint(fk_name, "risk_assessments", type_="foreignkey")
        checks = {item["name"] for item in inspector.get_check_constraints("risk_assessments")}
        if "ck_risk_assessments_phase" in checks:
            op.drop_constraint("ck_risk_assessments_phase", "risk_assessments", type_="check")
        for index_name in (
            "ix_risk_assessments_order_id",
            "ix_risk_assessments_position_id",
            "ix_risk_assessments_token_id",
        ):
            if _has_index("risk_assessments", index_name):
                op.drop_index(index_name, table_name="risk_assessments")
        _drop_column("risk_assessments", "sized_usd")
        _drop_column("risk_assessments", "phase")
        _drop_column("risk_assessments", "order_id")
        _drop_column("risk_assessments", "position_id")
        _drop_column("risk_assessments", "token_id")
        op.execute("DELETE FROM risk_assessments WHERE proposal_id IS NULL")
        op.alter_column(
            "risk_assessments", "proposal_id", existing_type=postgresql.UUID(), nullable=False
        )
