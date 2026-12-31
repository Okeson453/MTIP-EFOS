"""Phase 9 portfolio accounting, performance, and compounding tables.

Revision ID: 0035_phase9_capital
Revises: 0034_phase8_multichain
Create Date: 2026-12-31
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0035_phase9_capital"
down_revision: Union[str, None] = "0034_phase8_multichain"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = (
    "risk_limit_deviations",
    "phase9_capital_reservations",
    "compounding_events",
    "daily_performance_records",
    "portfolio_accounting_snapshots",
    "portfolio_cashflows",
    "compounding_configs",
)


def upgrade() -> None:
    bind = op.get_bind()
    from mtip.db.models.capital import (  # noqa: F401
        CompoundingConfig,
        CompoundingEvent,
        DailyPerformanceRecord,
        Phase9CapitalReservation,
        PortfolioAccountingSnapshot,
        PortfolioCashflow,
        RiskLimitDeviation,
    )

    CompoundingConfig.__table__.create(bind, checkfirst=True)
    PortfolioCashflow.__table__.create(bind, checkfirst=True)
    PortfolioAccountingSnapshot.__table__.create(bind, checkfirst=True)
    DailyPerformanceRecord.__table__.create(bind, checkfirst=True)
    CompoundingEvent.__table__.create(bind, checkfirst=True)
    Phase9CapitalReservation.__table__.create(bind, checkfirst=True)
    RiskLimitDeviation.__table__.create(bind, checkfirst=True)


def downgrade() -> None:
    for table in TABLES:
        op.drop_table(table)
