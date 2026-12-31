"""Phase 8 multi-chain intelligence tables.

Revision ID: 0034_phase8_multichain
Revises: 0033_phase7_tournament
Create Date: 2026-12-31
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0034_phase8_multichain"
down_revision: Union[str, None] = "0033_phase7_tournament"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = (
    "chain_provider_health",
    "chain_execution_readiness",
    "cross_chain_opportunities",
    "cross_chain_wallet_relations",
    "token_identity_relations",
    "normalized_chain_events",
)

PHASE8_INTELLIGENCE_CHAINS = ("ethereum", "bnb", "base", "arbitrum", "polygon")


def upgrade() -> None:
    bind = op.get_bind()
    from mtip.db.models.multichain import (  # noqa: F401
        ChainExecutionReadiness,
        ChainProviderHealth,
        CrossChainOpportunity,
        CrossChainWalletRelation,
        NormalizedChainEvent,
        TokenIdentityRelation,
    )

    NormalizedChainEvent.__table__.create(bind, checkfirst=True)
    TokenIdentityRelation.__table__.create(bind, checkfirst=True)
    CrossChainWalletRelation.__table__.create(bind, checkfirst=True)
    CrossChainOpportunity.__table__.create(bind, checkfirst=True)
    ChainExecutionReadiness.__table__.create(bind, checkfirst=True)
    ChainProviderHealth.__table__.create(bind, checkfirst=True)
    # Intelligence discovery only. Live execution remains separately gated.
    slugs = ", ".join(f"'{slug}'" for slug in PHASE8_INTELLIGENCE_CHAINS)
    op.execute(f"UPDATE chains SET is_enabled = true WHERE slug IN ({slugs})")


def downgrade() -> None:
    for table in TABLES:
        op.drop_table(table)
