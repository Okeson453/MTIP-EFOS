"""EOIU Phase 10 decision checker reviews.

Revision ID: 0026_eoiu_phase10_checker
Revises: 0025_eoiu_phase9_tournament
Create Date: 2026-12-31
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0026_eoiu_phase10_checker"
down_revision: Union[str, None] = "0025_eoiu_phase9_tournament"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    from mtip.db.models.agents import DecisionCheckerReview  # noqa: F401

    DecisionCheckerReview.__table__.create(bind, checkfirst=True)


def downgrade() -> None:
    op.drop_table("decision_checker_reviews")
