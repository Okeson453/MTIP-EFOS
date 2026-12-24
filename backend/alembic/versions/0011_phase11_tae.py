"""Phase 11 TAE snapshots, rollups, and attribution.

Revision ID: 0011_phase11_tae
Revises: 0010_phase10_mle
Create Date: 2026-12-24
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect
from sqlalchemy.dialects import postgresql

revision: str = "0011_phase11_tae"
down_revision: Union[str, None] = "0010_phase10_mle"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _inspector():
    return inspect(op.get_bind())


def _has_table(name: str) -> bool:
    return _inspector().has_table(name)


def _has_index(table: str, name: str) -> bool:
    return name in {item["name"] for item in _inspector().get_indexes(table)}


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
    if not _has_table("tae_snapshots"):
        op.create_table(
            "tae_snapshots",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column("as_of", sa.DateTime(timezone=True), primary_key=True, nullable=False),
            sa.Column("book", sa.String(length=16), nullable=False),
            sa.Column("result_label", sa.String(length=16), nullable=False),
            sa.Column(
                "payload",
                postgresql.JSONB(astext_type=sa.Text()),
                nullable=False,
                server_default=sa.text("'{}'::jsonb"),
            ),
            sa.CheckConstraint(
                "book IN ('live', 'paper', 'shadow', 'simulated')",
                name="ck_tae_snapshots_book",
            ),
        )
        if not _has_index("tae_snapshots", "ix_tae_snapshots_book_as_of"):
            op.create_index("ix_tae_snapshots_book_as_of", "tae_snapshots", ["book", "as_of"])
    op.execute(
        "SELECT create_hypertable('tae_snapshots', 'as_of', "
        "if_not_exists => TRUE, migrate_data => TRUE)"
    )
    op.execute(
        "SELECT add_retention_policy('tae_snapshots', INTERVAL '1825 days', if_not_exists => TRUE)"
    )

    if not _has_table("tae_rollups"):
        created_at, updated_at = _timestamps()
        op.create_table(
            "tae_rollups",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            created_at,
            updated_at,
            sa.Column("book", sa.String(length=16), nullable=False),
            sa.Column("result_label", sa.String(length=16), nullable=False),
            sa.Column("sample_state", sa.String(length=32), nullable=False),
            sa.Column(
                "payload",
                postgresql.JSONB(astext_type=sa.Text()),
                nullable=False,
                server_default=sa.text("'{}'::jsonb"),
            ),
            sa.Column("as_of", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("book", name="uq_tae_rollups_book"),
            sa.CheckConstraint(
                "book IN ('live', 'paper', 'shadow', 'simulated')",
                name="ck_tae_rollups_book",
            ),
        )

    if not _has_table("tae_attribution"):
        created_at, updated_at = _timestamps()
        op.create_table(
            "tae_attribution",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            created_at,
            updated_at,
            sa.Column("book", sa.String(length=16), nullable=False),
            sa.Column("dimension", sa.String(length=16), nullable=False),
            sa.Column("key", sa.String(length=128), nullable=False),
            sa.Column("result_label", sa.String(length=16), nullable=False),
            sa.Column("sample_state", sa.String(length=32), nullable=False),
            sa.Column(
                "payload",
                postgresql.JSONB(astext_type=sa.Text()),
                nullable=False,
                server_default=sa.text("'{}'::jsonb"),
            ),
            sa.Column("as_of", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint(
                "book",
                "dimension",
                "key",
                name="uq_tae_attribution_book_dimension_key",
            ),
            sa.CheckConstraint(
                "book IN ('live', 'paper', 'shadow', 'simulated')",
                name="ck_tae_attribution_book",
            ),
            sa.CheckConstraint(
                "dimension IN ('strategy', 'wallet', 'chain', 'agent')",
                name="ck_tae_attribution_dimension",
            ),
        )
        if not _has_index("tae_attribution", "ix_tae_attribution_book_dimension"):
            op.create_index(
                "ix_tae_attribution_book_dimension",
                "tae_attribution",
                ["book", "dimension"],
            )


def downgrade() -> None:
    if _has_table("tae_attribution"):
        op.drop_table("tae_attribution")
    if _has_table("tae_rollups"):
        op.drop_table("tae_rollups")
    if _has_table("tae_snapshots"):
        op.execute("SELECT remove_retention_policy('tae_snapshots', if_exists => TRUE)")
        op.drop_table("tae_snapshots")
