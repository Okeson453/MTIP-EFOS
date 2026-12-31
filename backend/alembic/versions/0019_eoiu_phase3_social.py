"""EOIU Phase 3 narrative and social authenticity tables.

Revision ID: 0019_eoiu_phase3_social
Revises: 0018_eoiu_phase2_intelligence
Create Date: 2026-12-31
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
from sqlalchemy import inspect

revision: str = "0019_eoiu_phase3_social"
down_revision: Union[str, None] = "0018_eoiu_phase2_intelligence"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    from mtip.db.models.intel import (  # noqa: F401
        NarrativeAssessment,
        SocialAuthenticityAssessment,
        SocialSignal,
    )

    SocialSignal.__table__.create(bind, checkfirst=True)
    NarrativeAssessment.__table__.create(bind, checkfirst=True)
    SocialAuthenticityAssessment.__table__.create(bind, checkfirst=True)


def downgrade() -> None:
    inspector = inspect(op.get_bind())
    for table in (
        "social_authenticity_assessments",
        "narrative_assessments",
        "social_signals",
    ):
        if inspector.has_table(table):
            op.drop_table(table)
