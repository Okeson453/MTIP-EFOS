"""EOIU Phase 9 strategy tournament records.

Revision ID: 0025_eoiu_phase9_tournament
Revises: 0024_eoiu_phase8_capital
Create Date: 2026-12-31
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0025_eoiu_phase9_tournament"
down_revision: Union[str, None] = "0024_eoiu_phase8_capital"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    from mtip.db.models.trading import StrategyTournamentRun  # noqa: F401

    StrategyTournamentRun.__table__.create(bind, checkfirst=True)


def downgrade() -> None:
    op.drop_table("strategy_tournament_runs")
