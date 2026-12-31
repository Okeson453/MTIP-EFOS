"""Phase 7 strategy tournament tables.

Revision ID: 0033_phase7_tournament
Revises: 0032_phase6_predictive
Create Date: 2026-12-31
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0033_phase7_tournament"
down_revision: Union[str, None] = "0032_phase6_predictive"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = (
    "strategy_capital_reservations",
    "allocation_recommendations",
    "optimization_experiments",
    "tournament_evaluations",
    "strategy_lifecycle_events",
    "strategy_version_records",
    "strategy_registry_entries",
)


def upgrade() -> None:
    bind = op.get_bind()
    from mtip.db.models.tournament import (  # noqa: F401
        AllocationRecommendation,
        OptimizationExperiment,
        StrategyCapitalReservation,
        StrategyLifecycleEvent,
        StrategyRegistryEntry,
        StrategyVersionRecord,
        TournamentEvaluation,
    )

    StrategyRegistryEntry.__table__.create(bind, checkfirst=True)
    StrategyVersionRecord.__table__.create(bind, checkfirst=True)
    StrategyLifecycleEvent.__table__.create(bind, checkfirst=True)
    TournamentEvaluation.__table__.create(bind, checkfirst=True)
    OptimizationExperiment.__table__.create(bind, checkfirst=True)
    AllocationRecommendation.__table__.create(bind, checkfirst=True)
    StrategyCapitalReservation.__table__.create(bind, checkfirst=True)


def downgrade() -> None:
    for table in TABLES:
        op.drop_table(table)
