"""Phase 12 AAL alerts, event history, delivery attempts, and reports.

Revision ID: 0012_phase12_aal
Revises: 0011_phase11_tae
Create Date: 2026-12-24
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect
from sqlalchemy.dialects import postgresql

revision: str = "0012_phase12_aal"
down_revision: Union[str, None] = "0011_phase11_tae"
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


def _has_unique(table: str, name: str) -> bool:
    if not _has_table(table):
        return False
    return name in {item["name"] for item in _inspector().get_unique_constraints(table)}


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
    if _has_table("notifications"):
        if not _has_column("notifications", "category"):
            op.add_column(
                "notifications",
                sa.Column(
                    "category",
                    sa.String(length=32),
                    nullable=False,
                    server_default="system",
                ),
            )
        if not _has_column("notifications", "dedupe_key"):
            op.add_column(
                "notifications",
                sa.Column("dedupe_key", sa.String(length=128), nullable=True),
            )
        if not _has_column("notifications", "source"):
            op.add_column(
                "notifications",
                sa.Column(
                    "source",
                    sa.String(length=64),
                    nullable=False,
                    server_default="aal",
                ),
            )
        if not _has_column("notifications", "result_label"):
            op.add_column(
                "notifications",
                sa.Column("result_label", sa.String(length=16), nullable=True),
            )
        if not _has_column("notifications", "acknowledged_at"):
            op.add_column(
                "notifications",
                sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
            )
        if not _has_column("notifications", "resolved_at"):
            op.add_column(
                "notifications",
                sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
            )
        if not _has_column("notifications", "acknowledged_by"):
            op.add_column(
                "notifications",
                sa.Column("acknowledged_by", sa.String(length=255), nullable=True),
            )
        if not _has_unique("notifications", "uq_notifications_dedupe_key"):
            op.create_unique_constraint(
                "uq_notifications_dedupe_key",
                "notifications",
                ["dedupe_key"],
            )
        _drop_check("notifications", "ck_notifications_status")
        if "ck_notifications_status" not in _check_names("notifications"):
            op.create_check_constraint(
                op.f("ck_notifications_status"),
                "notifications",
                "status IN ('pending', 'delivered', 'failed', 'acknowledged', 'resolved')",
            )
        if "ck_notifications_category" not in _check_names("notifications"):
            op.create_check_constraint(
                op.f("ck_notifications_category"),
                "notifications",
                "category IN ('security', 'trading', 'agent', 'risk', 'transaction', 'system')",
            )
        if not _has_index("notifications", "ix_notifications_category_status"):
            op.create_index(
                "ix_notifications_category_status",
                "notifications",
                ["category", "status"],
            )

    if not _has_table("aal_events"):
        op.create_table(
            "aal_events",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column("occurred_at", sa.DateTime(timezone=True), primary_key=True, nullable=False),
            sa.Column("category", sa.String(length=32), nullable=False),
            sa.Column("severity", sa.String(length=16), nullable=False),
            sa.Column("source", sa.String(length=64), nullable=False),
            sa.Column("title", sa.String(length=255), nullable=False),
            sa.Column("body", sa.String(length=4096), nullable=False),
            sa.Column("alert_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("result_label", sa.String(length=16), nullable=True),
            sa.Column(
                "payload",
                postgresql.JSONB(astext_type=sa.Text()),
                nullable=False,
                server_default=sa.text("'{}'::jsonb"),
            ),
            sa.Column("correlation_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.ForeignKeyConstraint(
                ["alert_id"],
                ["notifications.id"],
                name="fk_aal_events_alert_id_notifications",
                ondelete="SET NULL",
            ),
            sa.CheckConstraint(
                "category IN ('security', 'trading', 'agent', 'risk', 'transaction', 'system')",
                name="ck_aal_events_category",
            ),
            sa.CheckConstraint(
                "severity IN ('info', 'warning', 'critical')",
                name="ck_aal_events_severity",
            ),
        )
        if not _has_index("aal_events", "ix_aal_events_category_occurred"):
            op.create_index(
                "ix_aal_events_category_occurred",
                "aal_events",
                ["category", "occurred_at"],
            )
        if not _has_index("aal_events", "ix_aal_events_alert_id"):
            op.create_index("ix_aal_events_alert_id", "aal_events", ["alert_id"])
    op.execute(
        "SELECT create_hypertable('aal_events', 'occurred_at', "
        "if_not_exists => TRUE, migrate_data => TRUE)"
    )
    op.execute(
        "SELECT add_retention_policy('aal_events', INTERVAL '1825 days', if_not_exists => TRUE)"
    )

    if not _has_table("aal_delivery_attempts"):
        created_at, updated_at = _timestamps()
        op.create_table(
            "aal_delivery_attempts",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            created_at,
            updated_at,
            sa.Column("notification_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("channel", sa.String(length=16), nullable=False),
            sa.Column("status", sa.String(length=16), nullable=False),
            sa.Column("attempt_no", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("error", sa.String(length=1024), nullable=True),
            sa.Column("provider_message_id", sa.String(length=128), nullable=True),
            sa.Column("attempted_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(
                ["notification_id"],
                ["notifications.id"],
                name="fk_aal_delivery_attempts_notification_id_notifications",
                ondelete="CASCADE",
            ),
            sa.CheckConstraint(
                "channel IN ('dashboard', 'telegram', 'websocket', 'email')",
                name="ck_aal_delivery_attempts_channel",
            ),
            sa.CheckConstraint(
                "status IN ('pending', 'sent', 'failed', 'unconfigured', 'skipped')",
                name="ck_aal_delivery_attempts_status",
            ),
        )
        if not _has_index("aal_delivery_attempts", "ix_aal_delivery_attempts_notification_id"):
            op.create_index(
                "ix_aal_delivery_attempts_notification_id",
                "aal_delivery_attempts",
                ["notification_id"],
            )
        if not _has_index("aal_delivery_attempts", "ix_aal_delivery_attempts_notification"):
            op.create_index(
                "ix_aal_delivery_attempts_notification",
                "aal_delivery_attempts",
                ["notification_id", "attempted_at"],
            )

    if not _has_table("aal_reports"):
        created_at, updated_at = _timestamps()
        op.create_table(
            "aal_reports",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            created_at,
            updated_at,
            sa.Column("kind", sa.String(length=32), nullable=False),
            sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
            sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
            sa.Column("sample_state", sa.String(length=32), nullable=False),
            sa.Column(
                "payload",
                postgresql.JSONB(astext_type=sa.Text()),
                nullable=False,
                server_default=sa.text("'{}'::jsonb"),
            ),
            sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("kind", "period_start", name="uq_aal_reports_kind_period_start"),
            sa.CheckConstraint(
                "kind IN ('daily_performance', 'weekly_strategy')",
                name="ck_aal_reports_kind",
            ),
        )
        if not _has_index("aal_reports", "ix_aal_reports_kind"):
            op.create_index("ix_aal_reports_kind", "aal_reports", ["kind"])


def downgrade() -> None:
    if _has_table("aal_reports"):
        op.drop_table("aal_reports")
    if _has_table("aal_delivery_attempts"):
        op.drop_table("aal_delivery_attempts")
    if _has_table("aal_events"):
        op.execute("SELECT remove_retention_policy('aal_events', if_exists => TRUE)")
        op.drop_table("aal_events")
    if _has_table("notifications"):
        if _has_index("notifications", "ix_notifications_category_status"):
            op.drop_index("ix_notifications_category_status", table_name="notifications")
        _drop_check("notifications", "ck_notifications_category")
        _drop_check("notifications", "ck_notifications_status")
        if "ck_notifications_status" not in _check_names("notifications"):
            op.create_check_constraint(
                op.f("ck_notifications_status"),
                "notifications",
                "status IN ('pending', 'delivered', 'failed', 'acknowledged')",
            )
        if _has_unique("notifications", "uq_notifications_dedupe_key"):
            op.drop_constraint("uq_notifications_dedupe_key", "notifications", type_="unique")
        for column in (
            "acknowledged_by",
            "resolved_at",
            "acknowledged_at",
            "result_label",
            "source",
            "dedupe_key",
            "category",
        ):
            if _has_column("notifications", column):
                op.drop_column("notifications", column)
