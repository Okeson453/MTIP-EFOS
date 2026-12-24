"""Phase 2 ingestion checkpoints and adapter health snapshots.

Revision ID: 0002_phase2_ingestion
Revises: 0001_phase1_core_schema
Create Date: 2026-12-24
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect
from sqlalchemy.dialects import postgresql

revision: str = "0002_phase2_ingestion"
down_revision: Union[str, None] = "0001_phase1_core_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    return inspect(op.get_bind()).has_table(name)


def upgrade() -> None:
    if _has_table("ingestion_checkpoints") and _has_table("adapter_health_snapshots"):
        return
    op.create_table(
        "ingestion_checkpoints",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("worker_name", sa.String(length=64), nullable=False),
        sa.Column("chain_slug", sa.String(length=32), nullable=False),
        sa.Column("cursor", sa.String(length=128), nullable=False),
        sa.Column("detail", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.UniqueConstraint(
            "worker_name", "chain_slug", name="uq_ingestion_checkpoints_worker_chain"
        ),
    )
    op.create_index(
        "ix_ingestion_checkpoints_worker_name", "ingestion_checkpoints", ["worker_name"]
    )
    op.create_index("ix_ingestion_checkpoints_chain_slug", "ingestion_checkpoints", ["chain_slug"])

    op.create_table(
        "adapter_health_snapshots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("chain_slug", sa.String(length=32), nullable=False),
        sa.Column("family", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("latest_ref", sa.String(length=128), nullable=True),
        sa.Column("detail", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("market_data_reliable", sa.Boolean(), nullable=False),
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
        sa.UniqueConstraint("chain_slug", name="uq_adapter_health_snapshots_chain_slug"),
    )


def downgrade() -> None:
    if _has_table("adapter_health_snapshots"):
        op.drop_table("adapter_health_snapshots")
    if _has_table("ingestion_checkpoints"):
        op.drop_index("ix_ingestion_checkpoints_chain_slug", table_name="ingestion_checkpoints")
        op.drop_index("ix_ingestion_checkpoints_worker_name", table_name="ingestion_checkpoints")
        op.drop_table("ingestion_checkpoints")
