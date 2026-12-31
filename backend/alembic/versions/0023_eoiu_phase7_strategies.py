"""EOIU Phase 7 adaptive strategy families and selection records.

Revision ID: 0023_eoiu_phase7_strategies
Revises: 0022_eoiu_phase6_protection
Create Date: 2026-12-31
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
from sqlalchemy import inspect

revision: str = "0023_eoiu_phase7_strategies"
down_revision: Union[str, None] = "0022_eoiu_phase6_protection"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

FAMILIES = (
    "smart_money",
    "independent",
    "hybrid",
    "chase_high",
    "falling_knife",
    "short_hype",
    "short_breakdown",
)


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    op.execute("ALTER TABLE trading_strategies DROP CONSTRAINT IF EXISTS ck_trading_strategies_family")
    allowed = ", ".join(f"'{family}'" for family in FAMILIES)
    op.execute(
        "ALTER TABLE trading_strategies ADD CONSTRAINT ck_trading_strategies_family "
        f"CHECK (family IN ({allowed}))"
    )
    from mtip.db.models.trading import StrategySelection  # noqa: F401

    if not inspector.has_table("strategy_selections"):
        StrategySelection.__table__.create(bind, checkfirst=True)


def downgrade() -> None:
    inspector = inspect(op.get_bind())
    if inspector.has_table("strategy_selections"):
        op.drop_table("strategy_selections")
    op.execute("ALTER TABLE trading_strategies DROP CONSTRAINT IF EXISTS ck_trading_strategies_family")
    op.execute(
        "ALTER TABLE trading_strategies ADD CONSTRAINT ck_trading_strategies_family "
        "CHECK (family IN ('smart_money', 'independent', 'hybrid'))"
    )
