"""Query-aligned indexes for dashboard, scanner, graph, and price lookups.

Revision ID: 0016_performance_indexes
Revises: 0015_nonce_reservation_indexes
Create Date: 2026-12-25
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
from sqlalchemy import inspect, text

revision: str = "0016_performance_indexes"
down_revision: Union[str, None] = "0015_nonce_reservation_indexes"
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


def _create_index(name: str, table: str, columns: list[str], *, where: str | None = None) -> None:
    if not _has_table(table) or name in _index_names(table):
        return
    kwargs: dict[str, object] = {}
    if where is not None:
        kwargs["postgresql_where"] = text(where)
    op.create_index(name, table, columns, **kwargs)


def upgrade() -> None:
    _create_index(
        "ix_token_intelligence_reports_opportunity_status",
        "token_intelligence_reports",
        ["opportunity_status"],
    )
    _create_index(
        "ix_token_intelligence_reports_assessed_at",
        "token_intelligence_reports",
        ["assessed_at"],
    )
    _create_index(
        "ix_wallet_performance_window_flags",
        "wallet_performance",
        ["window", "profitable", "includes_unrealized_only", "data_complete"],
    )
    _create_index(
        "ix_wallet_relationships_strength_observed",
        "wallet_relationships",
        ["strength", "last_observed_at"],
    )
    _create_index(
        "ix_token_performance_token_price_observed",
        "token_performance",
        ["token_id", "observed_at"],
        where="price_usd IS NOT NULL",
    )
    _create_index("ix_processed_events_processed_at", "processed_events", ["processed_at"])


def downgrade() -> None:
    drops = (
        ("ix_processed_events_processed_at", "processed_events"),
        ("ix_token_performance_token_price_observed", "token_performance"),
        ("ix_wallet_relationships_strength_observed", "wallet_relationships"),
        ("ix_wallet_performance_window_flags", "wallet_performance"),
        ("ix_token_intelligence_reports_assessed_at", "token_intelligence_reports"),
        ("ix_token_intelligence_reports_opportunity_status", "token_intelligence_reports"),
    )
    for name, table in drops:
        if _has_table(table) and name in _index_names(table):
            op.drop_index(name, table_name=table)
