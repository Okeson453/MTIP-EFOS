"""EOIU Phase 5 opportunity rankings and cross-chain links.

Revision ID: 0021_eoiu_phase5_ranking
Revises: 0020_eoiu_phase4_predictive
Create Date: 2026-12-31
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
from sqlalchemy import inspect

revision: str = "0021_eoiu_phase5_ranking"
down_revision: Union[str, None] = "0020_eoiu_phase4_predictive"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    from mtip.db.models.intel import CrossChainLink, OpportunityRanking  # noqa: F401

    OpportunityRanking.__table__.create(bind, checkfirst=True)
    CrossChainLink.__table__.create(bind, checkfirst=True)


def downgrade() -> None:
    inspector = inspect(op.get_bind())
    for table in ("cross_chain_links", "opportunity_rankings"):
        if inspector.has_table(table):
            op.drop_table(table)
