"""Phase 1 Pump.fun intelligence tables.

Revision ID: 0027_pumpfun_intelligence
Revises: 0026_eoiu_phase10_checker
Create Date: 2026-12-31
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0027_pumpfun_intelligence"
down_revision: Union[str, None] = "0026_eoiu_phase10_checker"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = (
    "pumpfun_events",
    "pumpfun_pools",
    "pumpfun_graduations",
    "pumpfun_creators",
    "pumpfun_trades",
    "pumpfun_bonding_curves",
    "pumpfun_tokens",
)


def upgrade() -> None:
    bind = op.get_bind()
    from mtip.db.models.pumpfun import (  # noqa: F401
        PumpfunBondingCurve,
        PumpfunCreator,
        PumpfunEvent,
        PumpfunGraduation,
        PumpfunPool,
        PumpfunToken,
        PumpfunTrade,
    )

    PumpfunToken.__table__.create(bind, checkfirst=True)
    PumpfunBondingCurve.__table__.create(bind, checkfirst=True)
    PumpfunTrade.__table__.create(bind, checkfirst=True)
    PumpfunCreator.__table__.create(bind, checkfirst=True)
    PumpfunGraduation.__table__.create(bind, checkfirst=True)
    PumpfunPool.__table__.create(bind, checkfirst=True)
    PumpfunEvent.__table__.create(bind, checkfirst=True)


def downgrade() -> None:
    for table in TABLES:
        op.drop_table(table)
