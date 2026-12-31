"""EOIU Phase 6 adversarial and MEV protection tables.

Revision ID: 0022_eoiu_phase6_protection
Revises: 0021_eoiu_phase5_ranking
Create Date: 2026-12-31
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
from sqlalchemy import inspect

revision: str = "0022_eoiu_phase6_protection"
down_revision: Union[str, None] = "0021_eoiu_phase5_ranking"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    from mtip.db.models.intel import AdversarialAssessment, MevAssessment  # noqa: F401

    AdversarialAssessment.__table__.create(bind, checkfirst=True)
    MevAssessment.__table__.create(bind, checkfirst=True)


def downgrade() -> None:
    inspector = inspect(op.get_bind())
    for table in ("mev_assessments", "adversarial_assessments"):
        if inspector.has_table(table):
            op.drop_table(table)
