"""EOIU Phase 8 exit optimization and capital allocation records.

Revision ID: 0024_eoiu_phase8_capital
Revises: 0023_eoiu_phase7_strategies
Create Date: 2026-12-31
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
from sqlalchemy import inspect

revision: str = "0024_eoiu_phase8_capital"
down_revision: Union[str, None] = "0023_eoiu_phase7_strategies"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    from mtip.db.models.risk import CapitalAllocation, ExitOptimizationEvent  # noqa: F401

    ExitOptimizationEvent.__table__.create(bind, checkfirst=True)
    CapitalAllocation.__table__.create(bind, checkfirst=True)


def downgrade() -> None:
    inspector = inspect(op.get_bind())
    for table in ("capital_allocations", "exit_optimization_events"):
        if inspector.has_table(table):
            op.drop_table(table)
