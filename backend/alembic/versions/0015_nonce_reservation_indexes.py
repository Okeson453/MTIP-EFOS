"""Active nonce uniqueness so released nonces can be reused safely.

Revision ID: 0015_nonce_reservation_indexes
Revises: 0014_audit_remediation
Create Date: 2026-12-24
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
from sqlalchemy import inspect

revision: str = "0015_nonce_reservation_indexes"
down_revision: Union[str, None] = "0014_audit_remediation"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _inspector():
    return inspect(op.get_bind())


def _has_table(name: str) -> bool:
    return _inspector().has_table(name)


def _constraint_names(table: str) -> set[str]:
    if not _has_table(table):
        return set()
    return {item["name"] for item in _inspector().get_unique_constraints(table) if item.get("name")}


def _index_names(table: str) -> set[str]:
    if not _has_table(table):
        return set()
    return {item["name"] for item in _inspector().get_indexes(table) if item.get("name")}


def upgrade() -> None:
    if not _has_table("chain_nonce_reservations"):
        return
    constraints = _constraint_names("chain_nonce_reservations")
    if "uq_chain_nonce_reservations_chain_address_nonce" in constraints:
        op.drop_constraint(
            "uq_chain_nonce_reservations_chain_address_nonce",
            "chain_nonce_reservations",
            type_="unique",
        )
    if "uq_chain_nonce_reservations_active_nonce" not in _index_names("chain_nonce_reservations"):
        op.create_index(
            "uq_chain_nonce_reservations_active_nonce",
            "chain_nonce_reservations",
            ["chain_id", "address", "nonce"],
            unique=True,
            postgresql_where="status IN ('reserved', 'submitted')",
        )


def downgrade() -> None:
    if not _has_table("chain_nonce_reservations"):
        return
    if "uq_chain_nonce_reservations_active_nonce" in _index_names("chain_nonce_reservations"):
        op.drop_index(
            "uq_chain_nonce_reservations_active_nonce",
            table_name="chain_nonce_reservations",
        )
    if "uq_chain_nonce_reservations_chain_address_nonce" not in _constraint_names(
        "chain_nonce_reservations"
    ):
        op.create_unique_constraint(
            "uq_chain_nonce_reservations_chain_address_nonce",
            "chain_nonce_reservations",
            ["chain_id", "address", "nonce"],
        )
