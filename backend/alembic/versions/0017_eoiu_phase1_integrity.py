"""EOIU Phase 1 uniqueness for signed nonces and proposal orders.

Revision ID: 0017_eoiu_phase1_integrity
Revises: 0016_performance_indexes
Create Date: 2026-12-31
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
from sqlalchemy import inspect, text

revision: str = "0017_eoiu_phase1_integrity"
down_revision: Union[str, None] = "0016_performance_indexes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _inspector():
    return inspect(op.get_bind())


def _has_table(name: str) -> bool:
    return _inspector().has_table(name)


def _index_names(table: str) -> set[str]:
    if not _has_table(table):
        return set()
    return {item["name"] for item in _inspector().get_indexes(table) if item.get("name")}


def _unique_names(table: str) -> set[str]:
    if not _has_table(table):
        return set()
    return {item["name"] for item in _inspector().get_unique_constraints(table) if item.get("name")}


def upgrade() -> None:
    if _has_table("signing_attempts") and "uq_signing_attempts_signed_nonce" not in _index_names(
        "signing_attempts"
    ):
        op.create_index(
            "uq_signing_attempts_signed_nonce",
            "signing_attempts",
            ["nonce"],
            unique=True,
            postgresql_where=text("status = 'signed'"),
        )
    if _has_table("orders") and "uq_orders_proposal_id" not in _unique_names("orders"):
        op.create_unique_constraint("uq_orders_proposal_id", "orders", ["proposal_id"])


def downgrade() -> None:
    if _has_table("orders") and "uq_orders_proposal_id" in _unique_names("orders"):
        op.drop_constraint("uq_orders_proposal_id", "orders", type_="unique")
    if _has_table("signing_attempts") and "uq_signing_attempts_signed_nonce" in _index_names(
        "signing_attempts"
    ):
        op.drop_index("uq_signing_attempts_signed_nonce", table_name="signing_attempts")
