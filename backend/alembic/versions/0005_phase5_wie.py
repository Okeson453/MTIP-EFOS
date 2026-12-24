"""Phase 5 WIE clustering, funding provenance, reputation, and fingerprints.

Revision ID: 0005_phase5_wie
Revises: 0004_phase4_htis
Create Date: 2026-12-24
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect
from sqlalchemy.dialects import postgresql

revision: str = "0005_phase5_wie"
down_revision: Union[str, None] = "0004_phase4_htis"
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
    if not _has_column(table, column.name):
        op.add_column(table, column)


def _drop_column(table: str, column: str) -> None:
    if _has_table(table) and _has_column(table, column):
        op.drop_column(table, column)


def upgrade() -> None:
    _add_column("wallets", sa.Column("reputation_score", sa.Numeric(8, 4), nullable=True))
    _add_column(
        "wallets",
        sa.Column(
            "reputation",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    _add_column(
        "wallets",
        sa.Column(
            "fingerprint",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    _add_column(
        "wallet_clusters",
        sa.Column(
            "evidence",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    _add_column(
        "wallet_clusters",
        sa.Column("member_count", sa.Integer(), nullable=False, server_default="0"),
    )
    _add_column(
        "wallet_cluster_members",
        sa.Column(
            "evidence",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    if not _has_table("wallet_funding_paths"):
        op.create_table(
            "wallet_funding_paths",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column("chain_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("source_wallet_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("target_wallet_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("hop_count", sa.Integer(), nullable=False),
            sa.Column("asset", sa.String(length=64), nullable=False),
            sa.Column("strength", sa.String(length=16), nullable=False),
            sa.Column(
                "path",
                postgresql.JSONB(astext_type=sa.Text()),
                nullable=False,
                server_default=sa.text("'[]'::jsonb"),
            ),
            sa.Column(
                "evidence",
                postgresql.JSONB(astext_type=sa.Text()),
                nullable=False,
                server_default=sa.text("'{}'::jsonb"),
            ),
            sa.Column("observed_at", sa.DateTime(timezone=True), nullable=True),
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
            sa.ForeignKeyConstraint(["chain_id"], ["chains.id"], ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["source_wallet_id"], ["wallets.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["target_wallet_id"], ["wallets.id"], ondelete="CASCADE"),
            sa.UniqueConstraint(
                "source_wallet_id",
                "target_wallet_id",
                "hop_count",
                name="uq_wallet_funding_paths_hop",
            ),
        )
        op.create_index("ix_wallet_funding_paths_chain_id", "wallet_funding_paths", ["chain_id"])
    if not _has_table("wallet_token_links"):
        op.create_table(
            "wallet_token_links",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column("chain_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("wallet_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("token_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("role", sa.String(length=32), nullable=False),
            sa.Column("strength", sa.String(length=16), nullable=False),
            sa.Column(
                "evidence",
                postgresql.JSONB(astext_type=sa.Text()),
                nullable=False,
                server_default=sa.text("'{}'::jsonb"),
            ),
            sa.Column("first_observed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_observed_at", sa.DateTime(timezone=True), nullable=True),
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
            sa.ForeignKeyConstraint(["chain_id"], ["chains.id"], ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["wallet_id"], ["wallets.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["token_id"], ["tokens.id"], ondelete="CASCADE"),
            sa.UniqueConstraint("wallet_id", "token_id", "role", name="uq_wallet_token_links_role"),
        )
        op.create_index("ix_wallet_token_links_chain_id", "wallet_token_links", ["chain_id"])
        op.create_index("ix_wallet_token_links_wallet_id", "wallet_token_links", ["wallet_id"])
        op.create_index("ix_wallet_token_links_token_id", "wallet_token_links", ["token_id"])


def downgrade() -> None:
    if _has_table("wallet_token_links"):
        for index_name in (
            "ix_wallet_token_links_token_id",
            "ix_wallet_token_links_wallet_id",
            "ix_wallet_token_links_chain_id",
        ):
            if _has_index("wallet_token_links", index_name):
                op.drop_index(index_name, table_name="wallet_token_links")
        op.drop_table("wallet_token_links")
    if _has_table("wallet_funding_paths"):
        if _has_index("wallet_funding_paths", "ix_wallet_funding_paths_chain_id"):
            op.drop_index("ix_wallet_funding_paths_chain_id", table_name="wallet_funding_paths")
        op.drop_table("wallet_funding_paths")
    _drop_column("wallet_cluster_members", "evidence")
    _drop_column("wallet_clusters", "member_count")
    _drop_column("wallet_clusters", "evidence")
    _drop_column("wallets", "fingerprint")
    _drop_column("wallets", "reputation")
    _drop_column("wallets", "reputation_score")
