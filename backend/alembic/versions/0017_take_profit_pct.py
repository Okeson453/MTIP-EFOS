"""Add configurable take-profit percent to risk config.

Revision ID: 0017_take_profit_pct
Revises: 0016_performance_indexes
Create Date: 2026-12-31
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

revision: str = "0017_take_profit_pct"
down_revision: Union[str, None] = "0016_performance_indexes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_column(table: str, column: str) -> bool:
    inspector = inspect(op.get_bind())
    if not inspector.has_table(table):
        return False
    return column in {item["name"] for item in inspector.get_columns(table)}


def upgrade() -> None:
    if not _has_column("risk_config", "take_profit_pct"):
        op.add_column(
            "risk_config",
            sa.Column(
                "take_profit_pct",
                sa.Numeric(8, 6),
                nullable=False,
                server_default="0.20",
            ),
        )


def downgrade() -> None:
    if _has_column("risk_config", "take_profit_pct"):
        op.drop_column("risk_config", "take_profit_pct")
