"""EOIU Phase 4 momentum, lifecycle, wallet reliability, and validation tables.

Revision ID: 0020_eoiu_phase4_predictive
Revises: 0019_eoiu_phase3_social
Create Date: 2026-12-31
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
from sqlalchemy import inspect

revision: str = "0020_eoiu_phase4_predictive"
down_revision: Union[str, None] = "0019_eoiu_phase3_social"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    from mtip.db.models.intel import (  # noqa: F401
        ModelValidationRun,
        MomentumForecast,
        TokenLifecycleAssessment,
        WalletReliabilityScore,
    )

    MomentumForecast.__table__.create(bind, checkfirst=True)
    TokenLifecycleAssessment.__table__.create(bind, checkfirst=True)
    WalletReliabilityScore.__table__.create(bind, checkfirst=True)
    ModelValidationRun.__table__.create(bind, checkfirst=True)


def downgrade() -> None:
    inspector = inspect(op.get_bind())
    for table in (
        "model_validation_runs",
        "wallet_reliability_scores",
        "token_lifecycle_assessments",
        "momentum_forecasts",
    ):
        if inspector.has_table(table):
            op.drop_table(table)
