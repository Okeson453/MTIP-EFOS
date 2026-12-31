"""Phase 10 signer binding, authorization secrecy, and emergency scope.

Revision ID: 0036_phase10_security
Revises: 0035_phase9_capital
Create Date: 2026-12-31
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0036_phase10_security"
down_revision: Union[str, None] = "0035_phase9_capital"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "risk_authorizations",
        sa.Column("payload_step", sa.String(length=16), nullable=True),
    )
    op.add_column(
        "risk_authorizations",
        sa.Column("token_ciphertext", sa.String(length=512), nullable=True),
    )
    op.add_column(
        "operational_mode_state",
        sa.Column("emergency_scope", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("operational_mode_state", "emergency_scope")
    op.drop_column("risk_authorizations", "token_ciphertext")
    op.drop_column("risk_authorizations", "payload_step")
