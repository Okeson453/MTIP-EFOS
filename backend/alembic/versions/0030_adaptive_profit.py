"""Phase 4 adaptive profit capture tables.

Revision ID: 0030_adaptive_profit
Revises: 0029_copy_trading
Create Date: 2026-12-31
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0030_adaptive_profit"
down_revision: Union[str, None] = "0029_copy_trading"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = (
    "capital_release_events",
    "profit_decision_events",
    "position_profit_states",
    "executable_sell_quotes",
    "profit_capture_configs",
)


def upgrade() -> None:
    bind = op.get_bind()
    from mtip.db.models.profit import (  # noqa: F401
        CapitalReleaseEvent,
        ExecutableSellQuote,
        PositionProfitState,
        ProfitCaptureConfig,
        ProfitDecisionEvent,
    )

    ProfitCaptureConfig.__table__.create(bind, checkfirst=True)
    ExecutableSellQuote.__table__.create(bind, checkfirst=True)
    PositionProfitState.__table__.create(bind, checkfirst=True)
    ProfitDecisionEvent.__table__.create(bind, checkfirst=True)
    CapitalReleaseEvent.__table__.create(bind, checkfirst=True)


def downgrade() -> None:
    for table in TABLES:
        op.drop_table(table)
