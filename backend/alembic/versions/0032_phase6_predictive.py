"""Phase 6 predictive momentum and lifecycle tables.

Revision ID: 0032_phase6_predictive
Revises: 0031_momentum_continuation
Create Date: 2026-12-31
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0032_phase6_predictive"
down_revision: Union[str, None] = "0031_momentum_continuation"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = (
    "prediction_outcomes",
    "momentum_alerts",
    "predictive_signals",
    "lifecycle_prediction_transitions",
    "lifecycle_predictions",
    "momentum_intelligence_scores",
)


def upgrade() -> None:
    bind = op.get_bind()
    from mtip.db.models.predict import (  # noqa: F401
        LifecyclePrediction,
        LifecyclePredictionTransition,
        MomentumAlert,
        MomentumIntelligenceScore,
        PredictionOutcome,
        PredictiveSignal,
    )

    MomentumIntelligenceScore.__table__.create(bind, checkfirst=True)
    LifecyclePrediction.__table__.create(bind, checkfirst=True)
    LifecyclePredictionTransition.__table__.create(bind, checkfirst=True)
    PredictiveSignal.__table__.create(bind, checkfirst=True)
    PredictionOutcome.__table__.create(bind, checkfirst=True)
    MomentumAlert.__table__.create(bind, checkfirst=True)


def downgrade() -> None:
    for table in TABLES:
        op.drop_table(table)
