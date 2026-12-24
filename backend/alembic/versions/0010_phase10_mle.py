"""Phase 10 MLE orders, receipts, attempts, readiness, and EVM nonces.

Revision ID: 0010_phase10_mle
Revises: 0009_phase9_hre
Create Date: 2026-12-24
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect
from sqlalchemy.dialects import postgresql

revision: str = "0010_phase10_mle"
down_revision: Union[str, None] = "0009_phase9_hre"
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


def _has_check(table: str, name: str) -> bool:
    return name in {item["name"] for item in _inspector().get_check_constraints(table)}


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
    _add_column("orders", sa.Column("venue", sa.String(length=64), nullable=True))
    _add_column("orders", sa.Column("slippage_bps", sa.Integer(), nullable=True))
    _add_column("orders", sa.Column("priority_fee_native", sa.Numeric(38, 18), nullable=True))
    _add_column("orders", sa.Column("failure_reason", sa.String(length=1024), nullable=True))
    _add_column(
        "orders",
        sa.Column("result_label", sa.String(length=16), nullable=False, server_default="live"),
    )
    _add_column("orders", _jsonb("route"))
    _add_column("orders", sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True))
    _add_column("orders", sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True))
    if _has_table("orders") and not _has_check("orders", "ck_orders_result_label"):
        op.create_check_constraint(
            "ck_orders_result_label",
            "orders",
            "result_label IN ('paper', 'live')",
        )

    _add_column(
        "transaction_receipts",
        sa.Column("result_label", sa.String(length=16), nullable=False, server_default="live"),
    )
    if _has_table("transaction_receipts") and not _has_check(
        "transaction_receipts", "ck_transaction_receipts_result_label"
    ):
        op.create_check_constraint(
            "ck_transaction_receipts_result_label",
            "transaction_receipts",
            "result_label IN ('paper', 'live')",
        )

    if not _has_table("execution_attempts"):
        created_at, updated_at = _timestamps()
        op.create_table(
            "execution_attempts",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            created_at,
            updated_at,
            sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("proposal_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("chain_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("stage", sa.String(length=16), nullable=False),
            sa.Column("status", sa.String(length=16), nullable=False),
            sa.Column("reason", sa.String(length=1024), nullable=True),
            sa.Column(
                "result_label", sa.String(length=16), nullable=False, server_default="blocked"
            ),
            sa.Column("broadcast", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("idempotency_key", sa.String(length=128), nullable=False),
            _jsonb("detail"),
            sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["proposal_id"], ["trade_proposals.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["chain_id"], ["chains.id"], ondelete="SET NULL"),
            sa.UniqueConstraint(
                "idempotency_key", name="uq_execution_attempts_idempotency_key"
            ),
            sa.CheckConstraint(
                "stage IN ('quote', 'simulate', 'sign', 'broadcast', 'confirm', 'recover', 'gate')",
                name="ck_execution_attempts_stage",
            ),
            sa.CheckConstraint(
                "status IN ('succeeded', 'failed', 'blocked', 'skipped')",
                name="ck_execution_attempts_status",
            ),
            sa.CheckConstraint(
                "result_label IN ('live', 'paper', 'blocked')",
                name="ck_execution_attempts_result_label",
            ),
        )
        if not _has_index("execution_attempts", "ix_execution_attempts_order_id"):
            op.create_index("ix_execution_attempts_order_id", "execution_attempts", ["order_id"])
        if not _has_index("execution_attempts", "ix_execution_attempts_proposal_id"):
            op.create_index(
                "ix_execution_attempts_proposal_id", "execution_attempts", ["proposal_id"]
            )
        if not _has_index("execution_attempts", "ix_execution_attempts_status"):
            op.create_index("ix_execution_attempts_status", "execution_attempts", ["status"])

    if not _has_table("execution_chain_status"):
        created_at, updated_at = _timestamps()
        op.create_table(
            "execution_chain_status",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            created_at,
            updated_at,
            sa.Column("chain_slug", sa.String(length=32), nullable=False),
            sa.Column("family", sa.String(length=16), nullable=False),
            sa.Column("rpc_ok", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("quote_ready", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column(
                "simulation_ready", sa.Boolean(), nullable=False, server_default=sa.text("false")
            ),
            sa.Column(
                "signing_ready", sa.Boolean(), nullable=False, server_default=sa.text("false")
            ),
            sa.Column(
                "broadcast_allowed", sa.Boolean(), nullable=False, server_default=sa.text("false")
            ),
            sa.Column(
                "execution_supported",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("false"),
            ),
            sa.Column("reason", sa.String(length=1024), nullable=True),
            _jsonb("detail"),
            sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("chain_slug", name="uq_execution_chain_status_chain_slug"),
        )
        if not _has_index("execution_chain_status", "ix_execution_chain_status_chain_slug"):
            op.create_index(
                "ix_execution_chain_status_chain_slug",
                "execution_chain_status",
                ["chain_slug"],
            )

    if not _has_table("chain_nonces"):
        created_at, updated_at = _timestamps()
        op.create_table(
            "chain_nonces",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            created_at,
            updated_at,
            sa.Column("chain_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("address", sa.String(length=128), nullable=False),
            sa.Column("next_nonce", sa.BigInteger(), nullable=False, server_default="0"),
            sa.Column("observed_nonce", sa.BigInteger(), nullable=False, server_default="0"),
            sa.Column("last_reserved_nonce", sa.BigInteger(), nullable=True),
            sa.ForeignKeyConstraint(["chain_id"], ["chains.id"], ondelete="RESTRICT"),
            sa.UniqueConstraint("chain_id", "address", name="uq_chain_nonces_chain_address"),
        )


def downgrade() -> None:
    if _has_table("chain_nonces"):
        op.drop_table("chain_nonces")
    if _has_table("execution_chain_status"):
        op.drop_table("execution_chain_status")
    if _has_table("execution_attempts"):
        op.drop_table("execution_attempts")
    if _has_table("transaction_receipts"):
        if _has_check("transaction_receipts", "ck_transaction_receipts_result_label"):
            op.drop_constraint(
                "ck_transaction_receipts_result_label",
                "transaction_receipts",
                type_="check",
            )
        _drop_column("transaction_receipts", "result_label")
    if _has_table("orders"):
        if _has_check("orders", "ck_orders_result_label"):
            op.drop_constraint("ck_orders_result_label", "orders", type_="check")
        _drop_column("orders", "confirmed_at")
        _drop_column("orders", "submitted_at")
        _drop_column("orders", "route")
        _drop_column("orders", "result_label")
        _drop_column("orders", "failure_reason")
        _drop_column("orders", "priority_fee_native")
        _drop_column("orders", "slippage_bps")
        _drop_column("orders", "venue")
