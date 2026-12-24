"""Phase 5 WIE clustering, funding provenance, reputation, and fingerprints.

Revision ID: 0005_phase5_wie
Revises: 0004_phase4_htis
Create Date: 2026-12-24
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005_phase5_wie"
down_revision: Union[str, None] = "0004_phase4_htis"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("wallets", sa.Column("reputation_score", sa.Numeric(8, 4), nullable=True))
    op.add_column(
        "wallets",
        sa.Column(
            "reputation",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.add_column(
        "wallets",
        sa.Column(
            "fingerprint",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.add_column(
        "wallet_clusters",
        sa.Column(
            "evidence",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.add_column(
        "wallet_clusters",
        sa.Column("member_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "wallet_cluster_members",
        sa.Column(
            "evidence",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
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
    op.drop_index("ix_wallet_token_links_token_id", table_name="wallet_token_links")
    op.drop_index("ix_wallet_token_links_wallet_id", table_name="wallet_token_links")
    op.drop_index("ix_wallet_token_links_chain_id", table_name="wallet_token_links")
    op.drop_table("wallet_token_links")
    op.drop_index("ix_wallet_funding_paths_chain_id", table_name="wallet_funding_paths")
    op.drop_table("wallet_funding_paths")
    op.drop_column("wallet_cluster_members", "evidence")
    op.drop_column("wallet_clusters", "member_count")
    op.drop_column("wallet_clusters", "evidence")
    op.drop_column("wallets", "fingerprint")
    op.drop_column("wallets", "reputation")
    op.drop_column("wallets", "reputation_score")
