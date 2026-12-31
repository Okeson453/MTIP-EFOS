"""Phase 10 signer binding, authorization secrecy, and emergency scope.

Revision ID: 0036_phase10_security
Revises: 0035_phase9_capital
Create Date: 2026-12-31
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect
from sqlalchemy.dialects import postgresql

revision: str = "0036_phase10_security"
down_revision: Union[str, None] = "0035_phase9_capital"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_column(table: str, column: str) -> bool:
    inspector = inspect(op.get_bind())
    if not inspector.has_table(table):
        return False
    return column in {item["name"] for item in inspector.get_columns(table)}


def upgrade() -> None:
    # 0001 create_all uses the current ORM, so a fresh database may already
    # contain these columns before this revision runs.
    if not _has_column("risk_authorizations", "payload_step"):
        op.add_column(
            "risk_authorizations",
            sa.Column("payload_step", sa.String(length=16), nullable=True),
        )
    if not _has_column("risk_authorizations", "token_ciphertext"):
        op.add_column(
            "risk_authorizations",
            sa.Column("token_ciphertext", sa.String(length=512), nullable=True),
        )
    if not _has_column("operational_mode_state", "emergency_scope"):
        op.add_column(
            "operational_mode_state",
            sa.Column("emergency_scope", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        )


def downgrade() -> None:
    if _has_column("operational_mode_state", "emergency_scope"):
        op.drop_column("operational_mode_state", "emergency_scope")
    if _has_column("risk_authorizations", "token_ciphertext"):
        op.drop_column("risk_authorizations", "token_ciphertext")
    if _has_column("risk_authorizations", "payload_step"):
        op.drop_column("risk_authorizations", "payload_step")
