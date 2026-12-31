"""Phase 3 copy-trading tables.

Revision ID: 0029_copy_trading
Revises: 0028_specialist_intelligence
Create Date: 2026-12-31
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0029_copy_trading"
down_revision: Union[str, None] = "0028_specialist_intelligence"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = (
    "copy_attributions",
    "follower_copy_positions",
    "copy_orders",
    "copy_signals",
    "copy_wallet_positions",
    "copy_wallet_events",
    "tracked_copy_wallets",
    "copy_trading_configs",
)


def upgrade() -> None:
    bind = op.get_bind()
    from mtip.db.models.copytrade import (  # noqa: F401
        CopyAttribution,
        CopyOrder,
        CopySignal,
        CopyTradingConfig,
        CopyWalletEvent,
        CopyWalletPosition,
        FollowerCopyPosition,
        TrackedCopyWallet,
    )

    CopyTradingConfig.__table__.create(bind, checkfirst=True)
    TrackedCopyWallet.__table__.create(bind, checkfirst=True)
    CopyWalletEvent.__table__.create(bind, checkfirst=True)
    CopyWalletPosition.__table__.create(bind, checkfirst=True)
    CopySignal.__table__.create(bind, checkfirst=True)
    CopyOrder.__table__.create(bind, checkfirst=True)
    FollowerCopyPosition.__table__.create(bind, checkfirst=True)
    CopyAttribution.__table__.create(bind, checkfirst=True)


def downgrade() -> None:
    for table in TABLES:
        op.drop_table(table)
