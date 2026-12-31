"""Phase 2 specialist outputs, health, lifecycle transitions, and 7d wallets.

Revision ID: 0028_specialist_intelligence
Revises: 0027_pumpfun_intelligence
Create Date: 2026-12-31
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
from sqlalchemy import inspect

revision: str = "0028_specialist_intelligence"
down_revision: Union[str, None] = "0027_pumpfun_intelligence"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = (
    "opportunity_ranking_history",
    "token_lifecycle_transitions",
    "specialist_health",
    "specialist_outputs",
)


def _window_constraint_name() -> str | None:
    inspector = inspect(op.get_bind())
    for item in inspector.get_check_constraints("wallet_performance"):
        sql = str(item.get("sqltext") or "")
        name = item.get("name")
        if name and "window" in sql:
            return str(name)
    return None


def upgrade() -> None:
    bind = op.get_bind()
    from mtip.db.models.specialists import (  # noqa: F401
        OpportunityRankingHistory,
        SpecialistHealth,
        SpecialistOutput,
        TokenLifecycleTransition,
    )

    SpecialistOutput.__table__.create(bind, checkfirst=True)
    SpecialistHealth.__table__.create(bind, checkfirst=True)
    TokenLifecycleTransition.__table__.create(bind, checkfirst=True)
    OpportunityRankingHistory.__table__.create(bind, checkfirst=True)
    existing = _window_constraint_name()
    if existing:
        op.drop_constraint(existing, "wallet_performance", type_="check")
    op.create_check_constraint(
        "ck_wallet_performance_window",
        "wallet_performance",
        "\"window\" IN ('7d', '30d', '90d', 'lifetime')",
    )


def downgrade() -> None:
    existing = _window_constraint_name()
    if existing:
        op.drop_constraint(existing, "wallet_performance", type_="check")
    op.create_check_constraint(
        "ck_wallet_performance_window",
        "wallet_performance",
        "\"window\" IN ('30d', '90d', 'lifetime')",
    )
    for table in TABLES:
        op.drop_table(table)
