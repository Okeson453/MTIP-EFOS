"""EOIU Phase 2 launch, consensus, and whale intelligence tables.

Revision ID: 0018_eoiu_phase2_intelligence
Revises: 0017_eoiu_phase1_integrity
Create Date: 2026-12-31
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
from sqlalchemy import inspect

revision: str = "0018_eoiu_phase2_intelligence"
down_revision: Union[str, None] = "0017_eoiu_phase1_integrity"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(name: str) -> bool:
    return inspect(op.get_bind()).has_table(name)


def upgrade() -> None:
    bind = op.get_bind()
    from mtip.db.models.intel import (  # noqa: F401
        LaunchHuntCandidate,
        TokenHolderSnapshot,
        WalletConsensusSignal,
        WalletIndependenceAssessment,
        WhaleEvent,
    )

    LaunchHuntCandidate.__table__.create(bind, checkfirst=True)
    WalletIndependenceAssessment.__table__.create(bind, checkfirst=True)
    WalletConsensusSignal.__table__.create(bind, checkfirst=True)
    TokenHolderSnapshot.__table__.create(bind, checkfirst=True)
    WhaleEvent.__table__.create(bind, checkfirst=True)


def downgrade() -> None:
    for table in (
        "whale_events",
        "token_holder_snapshots",
        "wallet_consensus_signals",
        "wallet_independence_assessments",
        "launch_hunt_candidates",
    ):
        if _has_table(table):
            op.drop_table(table)
