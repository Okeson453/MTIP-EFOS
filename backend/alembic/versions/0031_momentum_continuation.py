"""Phase 5 momentum continuation tables.

Revision ID: 0031_momentum_continuation
Revises: 0030_adaptive_profit
Create Date: 2026-12-31
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0031_momentum_continuation"
down_revision: Union[str, None] = "0030_adaptive_profit"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = (
    "momentum_outcome_reviews",
    "momentum_decision_events",
    "momentum_continuation_assessments",
    "momentum_continuation_configs",
)


def upgrade() -> None:
    bind = op.get_bind()
    from mtip.db.models.momentum import (  # noqa: F401
        MomentumContinuationAssessment,
        MomentumContinuationConfig,
        MomentumDecisionEvent,
        MomentumOutcomeReview,
    )

    MomentumContinuationConfig.__table__.create(bind, checkfirst=True)
    MomentumContinuationAssessment.__table__.create(bind, checkfirst=True)
    MomentumDecisionEvent.__table__.create(bind, checkfirst=True)
    MomentumOutcomeReview.__table__.create(bind, checkfirst=True)


def downgrade() -> None:
    for table in TABLES:
        op.drop_table(table)
