"""Audit remediation: auth sessions, signer binding, reservations, equity, nonces.

Revision ID: 0014_audit_remediation
Revises: 0013_phase15_deployment
Create Date: 2026-12-24
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect
from sqlalchemy.dialects import postgresql

revision: str = "0014_audit_remediation"
down_revision: Union[str, None] = "0013_phase15_deployment"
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
    if _has_table("api_keys"):
        if not _has_column("api_keys", "scopes"):
            op.add_column(
                "api_keys",
                sa.Column(
                    "scopes",
                    postgresql.JSONB(),
                    nullable=False,
                    server_default=sa.text("'[]'::jsonb"),
                ),
            )
        if not _has_column("api_keys", "expires_at"):
            op.add_column(
                "api_keys", sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True)
            )
        if not _has_column("api_keys", "revoked_at"):
            op.add_column(
                "api_keys", sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True)
            )

    if not _has_table("auth_sessions"):
        created_at, updated_at = _timestamps()
        op.create_table(
            "auth_sessions",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column(
                "user_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("jti", sa.String(64), nullable=False),
            sa.Column("refresh_token_hash", sa.String(64), nullable=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("refresh_expires_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("authenticated_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("mfa_verified_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("step_up_at", sa.DateTime(timezone=True), nullable=True),
            created_at,
            updated_at,
            sa.UniqueConstraint("jti", name="uq_auth_sessions_jti"),
        )
        op.create_index("ix_auth_sessions_user_id", "auth_sessions", ["user_id"])

    if _has_table("risk_authorizations"):
        columns = {
            "chain_id": sa.Column(
                "chain_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("chains.id", ondelete="RESTRICT"),
                nullable=True,
            ),
            "chain_slug": sa.Column("chain_slug", sa.String(32), nullable=True),
            "wallet_address": sa.Column("wallet_address", sa.String(128), nullable=True),
            "key_reference": sa.Column("key_reference", sa.String(64), nullable=True),
            "transaction_intent": sa.Column("transaction_intent", sa.String(32), nullable=True),
            "side": sa.Column("side", sa.String(8), nullable=True),
            "max_notional_usd": sa.Column("max_notional_usd", sa.Numeric(38, 8), nullable=True),
            "payload_hash": sa.Column("payload_hash", sa.String(64), nullable=True),
        }
        for name, column in columns.items():
            if not _has_column("risk_authorizations", name):
                op.add_column("risk_authorizations", column)

    if _has_table("signing_attempts"):
        if not _has_column("signing_attempts", "proposal_id"):
            op.add_column(
                "signing_attempts",
                sa.Column(
                    "proposal_id",
                    postgresql.UUID(as_uuid=True),
                    sa.ForeignKey("trade_proposals.id", ondelete="SET NULL"),
                    nullable=True,
                ),
            )
        if not _has_column("signing_attempts", "simulation_result"):
            op.add_column(
                "signing_attempts",
                sa.Column("simulation_result", postgresql.JSONB(), nullable=True),
            )
        if not _has_column("signing_attempts", "tx_hash"):
            op.add_column("signing_attempts", sa.Column("tx_hash", sa.String(128), nullable=True))

    if not _has_table("risk_reservations"):
        created_at, updated_at = _timestamps()
        op.create_table(
            "risk_reservations",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column(
                "proposal_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("trade_proposals.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "token_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("tokens.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column(
                "chain_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("chains.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("mode", sa.String(8), nullable=False),
            sa.Column("notional_usd", sa.Numeric(38, 8), nullable=False),
            sa.Column("status", sa.String(16), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("release_reason", sa.String(128), nullable=True),
            created_at,
            updated_at,
            sa.UniqueConstraint("proposal_id", name="uq_risk_reservations_proposal_id"),
            sa.CheckConstraint(
                "status IN ('active', 'released', 'converted', 'expired')",
                name="ck_risk_reservations_status",
            ),
            sa.CheckConstraint("mode IN ('paper', 'live')", name="ck_risk_reservations_mode"),
        )
        op.create_index("ix_risk_reservations_proposal_id", "risk_reservations", ["proposal_id"])
        op.create_index("ix_risk_reservations_status", "risk_reservations", ["status"])

    if not _has_table("portfolio_equity_snapshots"):
        op.create_table(
            "portfolio_equity_snapshots",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column("as_of", sa.DateTime(timezone=True), nullable=False),
            sa.Column("mode", sa.String(8), nullable=False),
            sa.Column("equity_usd", sa.Numeric(38, 8), nullable=False),
            sa.Column("high_water_mark_usd", sa.Numeric(38, 8), nullable=False),
            sa.Column("realized_pnl_usd", sa.Numeric(38, 8), nullable=True),
            sa.Column("unrealized_pnl_usd", sa.Numeric(38, 8), nullable=True),
            sa.Column("fees_usd", sa.Numeric(38, 8), nullable=True),
            sa.Column("source", sa.String(32), nullable=False, server_default="ledger"),
            sa.UniqueConstraint("mode", "as_of", name="uq_portfolio_equity_snapshots_mode_as_of"),
            sa.CheckConstraint(
                "mode IN ('paper', 'live')", name="ck_portfolio_equity_snapshots_mode"
            ),
        )
        op.create_index(
            "ix_portfolio_equity_snapshots_as_of", "portfolio_equity_snapshots", ["as_of"]
        )

    if not _has_table("chain_nonce_reservations"):
        created_at, updated_at = _timestamps()
        op.create_table(
            "chain_nonce_reservations",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column(
                "chain_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("chains.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column("address", sa.String(128), nullable=False),
            sa.Column("nonce", sa.BigInteger(), nullable=False),
            sa.Column("proposal_key", sa.String(128), nullable=False),
            sa.Column("status", sa.String(16), nullable=False),
            sa.Column("tx_hash", sa.String(128), nullable=True),
            created_at,
            updated_at,
            sa.UniqueConstraint(
                "chain_id",
                "address",
                "nonce",
                name="uq_chain_nonce_reservations_chain_address_nonce",
            ),
            sa.UniqueConstraint("proposal_key", name="uq_chain_nonce_reservations_proposal_key"),
            sa.CheckConstraint(
                "status IN ('reserved', 'submitted', 'confirmed', 'released', 'replaced', 'dropped')",
                name="ck_chain_nonce_reservations_status",
            ),
        )

    if _has_table("wallet_watchlists") and not _has_column("wallet_watchlists", "owner_user_id"):
        op.add_column(
            "wallet_watchlists",
            sa.Column(
                "owner_user_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
        )
        op.create_index(
            "ix_wallet_watchlists_owner_user_id", "wallet_watchlists", ["owner_user_id"]
        )


def downgrade() -> None:
    if _has_table("wallet_watchlists") and _has_column("wallet_watchlists", "owner_user_id"):
        op.drop_index("ix_wallet_watchlists_owner_user_id", table_name="wallet_watchlists")
        op.drop_column("wallet_watchlists", "owner_user_id")
    if _has_table("chain_nonce_reservations"):
        op.drop_table("chain_nonce_reservations")
    if _has_table("portfolio_equity_snapshots"):
        op.drop_table("portfolio_equity_snapshots")
    if _has_table("risk_reservations"):
        op.drop_table("risk_reservations")
    if _has_table("signing_attempts"):
        for column in ("tx_hash", "simulation_result", "proposal_id"):
            if _has_column("signing_attempts", column):
                op.drop_column("signing_attempts", column)
    if _has_table("risk_authorizations"):
        for column in (
            "payload_hash",
            "max_notional_usd",
            "side",
            "transaction_intent",
            "key_reference",
            "wallet_address",
            "chain_slug",
            "chain_id",
        ):
            if _has_column("risk_authorizations", column):
                op.drop_column("risk_authorizations", column)
    if _has_table("auth_sessions"):
        op.drop_table("auth_sessions")
    if _has_table("api_keys"):
        for column in ("revoked_at", "expires_at", "scopes"):
            if _has_column("api_keys", column):
                op.drop_column("api_keys", column)
