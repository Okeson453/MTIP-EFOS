"""Phase 15 live deployment, MFA, vault, DLQ, and reconciliation.

Revision ID: 0013_phase15_deployment
Revises: 0012_phase12_aal
Create Date: 2026-12-24
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect
from sqlalchemy.dialects import postgresql

revision: str = "0013_phase15_deployment"
down_revision: Union[str, None] = "0012_phase12_aal"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _inspector():
    return inspect(op.get_bind())


def _has_table(name: str) -> bool:
    return _inspector().has_table(name)


def _has_column(table: str, column: str) -> bool:
    if not _has_table(table):
        return False
    return column in {item["name"] for item in _inspector().get_columns(table)}


def _has_index(table: str, name: str) -> bool:
    if not _has_table(table):
        return False
    return name in {item["name"] for item in _inspector().get_indexes(table)}


def _check_names(table: str) -> set[str]:
    if not _has_table(table):
        return set()
    return {item["name"] for item in _inspector().get_check_constraints(table) if item["name"]}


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


def _drop_check(table: str, name: str) -> None:
    if name in _check_names(table):
        op.drop_constraint(op.f(name), table, type_="check")


def upgrade() -> None:
    if _has_table("risk_config") and not _has_column("risk_config", "live_capital_usd"):
        op.add_column(
            "risk_config",
            sa.Column("live_capital_usd", sa.Numeric(38, 8), nullable=True),
        )

    if not _has_table("mfa_credentials"):
        created_at, updated_at = _timestamps()
        op.create_table(
            "mfa_credentials",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            created_at,
            updated_at,
            sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("secret_encrypted", sa.String(length=512), nullable=False),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.UniqueConstraint("user_id", name="uq_mfa_credentials_user_id"),
        )
        if not _has_index("mfa_credentials", "ix_mfa_credentials_user_id"):
            op.create_index("ix_mfa_credentials_user_id", "mfa_credentials", ["user_id"])

    if not _has_table("encrypted_secrets"):
        created_at, updated_at = _timestamps()
        op.create_table(
            "encrypted_secrets",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            created_at,
            updated_at,
            sa.Column("name", sa.String(length=64), nullable=False),
            sa.Column("ciphertext", sa.String(length=4096), nullable=False),
            sa.Column("key_version", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("rotated_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("rotated_by", sa.String(length=255), nullable=True),
            sa.UniqueConstraint("name", name="uq_encrypted_secrets_name"),
        )

    if not _has_table("secret_rotation_events"):
        created_at, updated_at = _timestamps()
        op.create_table(
            "secret_rotation_events",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            created_at,
            updated_at,
            sa.Column("secret_name", sa.String(length=64), nullable=False),
            sa.Column("key_version", sa.Integer(), nullable=False),
            sa.Column("rotated_by", sa.String(length=255), nullable=False),
            sa.Column("status", sa.String(length=32), nullable=False),
            sa.Column("detail", sa.String(length=1024), nullable=True),
        )
        if not _has_index("secret_rotation_events", "ix_secret_rotation_events_secret_name"):
            op.create_index(
                "ix_secret_rotation_events_secret_name",
                "secret_rotation_events",
                ["secret_name"],
            )

    if not _has_table("deployment_state"):
        created_at, updated_at = _timestamps()
        op.create_table(
            "deployment_state",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            created_at,
            updated_at,
            sa.Column("profile", sa.String(length=64), nullable=False),
            sa.Column(
                "live_activation_confirmed",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            ),
            sa.Column("live_activation_confirmed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("live_activation_confirmed_by", sa.String(length=255), nullable=True),
            sa.Column(
                "withdrawals_allowed",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            ),
            sa.Column(
                "treasury_signing_allowed",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            ),
            sa.Column(
                "treasury_separation_enforced",
                sa.Boolean(),
                nullable=False,
                server_default=sa.true(),
            ),
            sa.Column(
                "supported_chains",
                postgresql.JSONB(astext_type=sa.Text()),
                nullable=False,
                server_default=sa.text("'[]'::jsonb"),
            ),
            sa.Column(
                "last_readiness",
                postgresql.JSONB(astext_type=sa.Text()),
                nullable=False,
                server_default=sa.text("'{}'::jsonb"),
            ),
            sa.Column("last_reconciled_at", sa.DateTime(timezone=True), nullable=True),
            sa.UniqueConstraint("profile", name="uq_deployment_state_profile"),
            sa.CheckConstraint(
                "withdrawals_allowed = false",
                name="ck_deployment_state_withdrawals_restricted",
            ),
            sa.CheckConstraint(
                "treasury_signing_allowed = false",
                name="ck_deployment_state_treasury_signing_restricted",
            ),
        )

    if not _has_table("dead_letter_records"):
        created_at, updated_at = _timestamps()
        op.create_table(
            "dead_letter_records",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            created_at,
            updated_at,
            sa.Column("event_type", sa.String(length=128), nullable=False),
            sa.Column("idempotency_key", sa.String(length=128), nullable=False),
            sa.Column("correlation_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column(
                "payload",
                postgresql.JSONB(astext_type=sa.Text()),
                nullable=False,
                server_default=sa.text("'{}'::jsonb"),
            ),
            sa.Column("reason", sa.String(length=1024), nullable=False),
            sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
            sa.Column("replayed_at", sa.DateTime(timezone=True), nullable=True),
            sa.UniqueConstraint(
                "idempotency_key", name="uq_dead_letter_records_idempotency_key"
            ),
            sa.CheckConstraint(
                "status IN ('pending', 'replayed', 'discarded')",
                name="ck_dead_letter_records_status",
            ),
        )
        if not _has_index("dead_letter_records", "ix_dead_letter_records_event_type"):
            op.create_index(
                "ix_dead_letter_records_event_type", "dead_letter_records", ["event_type"]
            )
        if not _has_index("dead_letter_records", "ix_dead_letter_records_status"):
            op.create_index("ix_dead_letter_records_status", "dead_letter_records", ["status"])

    if not _has_table("reconciliation_runs"):
        created_at, updated_at = _timestamps()
        op.create_table(
            "reconciliation_runs",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            created_at,
            updated_at,
            sa.Column("live_orders", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("receipts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("balanced", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column(
                "mismatches",
                postgresql.JSONB(astext_type=sa.Text()),
                nullable=False,
                server_default=sa.text("'[]'::jsonb"),
            ),
            sa.Column("note", sa.String(length=1024), nullable=False),
            sa.Column("ran_at", sa.DateTime(timezone=True), nullable=False),
        )


def downgrade() -> None:
    if _has_table("reconciliation_runs"):
        op.drop_table("reconciliation_runs")
    if _has_table("dead_letter_records"):
        op.drop_table("dead_letter_records")
    if _has_table("deployment_state"):
        _drop_check("deployment_state", "ck_deployment_state_withdrawals_restricted")
        _drop_check("deployment_state", "ck_deployment_state_treasury_signing_restricted")
        op.drop_table("deployment_state")
    if _has_table("secret_rotation_events"):
        op.drop_table("secret_rotation_events")
    if _has_table("encrypted_secrets"):
        op.drop_table("encrypted_secrets")
    if _has_table("mfa_credentials"):
        op.drop_table("mfa_credentials")
    if _has_table("risk_config") and _has_column("risk_config", "live_capital_usd"):
        op.drop_column("risk_config", "live_capital_usd")
