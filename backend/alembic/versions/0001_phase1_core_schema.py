"""Phase 1 core schema, hypertables, retention, and chain seeds.

Revision ID: 0001_phase1_core_schema
Revises:
Create Date: 2026-12-24
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
from sqlalchemy.orm import Session

from mtip.db import models as _models  # noqa: F401
from mtip.db.base import Base
from mtip.db.models.chains import Chain
from mtip.db.models.identity import Role
from mtip.db.schema import HYPERTABLES
from mtip.db.seed import CHAIN_SEEDS, ROLE_SEEDS

revision: str = "0001_phase1_core_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

RETENTION_POLICIES: tuple[tuple[str, str], ...] = (
    ("token_performance", "730 days"),
    ("historical_balances", "1825 days"),
    ("strategy_signals", "365 days"),
    ("portfolio_balances", "1825 days"),
    ("stop_loss_events", "1825 days"),
    ("trailing_stop_events", "1825 days"),
    ("audit_events", "2555 days"),
)

COMPRESSION: tuple[tuple[str, str, str], ...] = (
    ("token_performance", "token_id", "7 days"),
    ("historical_balances", "wallet_id, token_id", "30 days"),
    ("transactions", "chain_id", "30 days"),
    ("audit_events", "action", "30 days"),
)


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS timescaledb")
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")

    bind = op.get_bind()
    Base.metadata.create_all(bind)

    for table, time_column in HYPERTABLES:
        op.execute(
            f"SELECT create_hypertable('{table}', '{time_column}', "
            "if_not_exists => TRUE, migrate_data => TRUE)"
        )

    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_transactions_chain_hash_time "
        "ON transactions (chain_id, tx_hash, block_time)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_transactions_block_time_brin "
        "ON transactions USING BRIN (block_time)"
    )

    for table, segment_by, after in COMPRESSION:
        op.execute(
            f"ALTER TABLE {table} SET ("
            "timescaledb.compress, "
            f"timescaledb.compress_segmentby = '{segment_by}'"
            ")"
        )
        op.execute(
            f"SELECT add_compression_policy('{table}', INTERVAL '{after}', if_not_exists => TRUE)"
        )

    for table, interval in RETENTION_POLICIES:
        op.execute(
            f"SELECT add_retention_policy('{table}', INTERVAL '{interval}', if_not_exists => TRUE)"
        )

    session = Session(bind=bind)
    for row in CHAIN_SEEDS:
        session.add(Chain(**row))
    for name, description in ROLE_SEEDS:
        session.add(Role(name=name.value, description=description))
    session.flush()


def downgrade() -> None:
    op.execute(
        """
        DO $$
        DECLARE
            job RECORD;
        BEGIN
            FOR job IN
                SELECT job_id
                FROM timescaledb_information.jobs
                WHERE hypertable_schema = 'public'
            LOOP
                PERFORM alter_job(job.job_id, scheduled => false);
            END LOOP;
        END
        $$;
        """
    )
    for table, _interval in RETENTION_POLICIES:
        op.execute(f"SELECT remove_retention_policy('{table}', if_exists => TRUE)")
    for table, _segment_by, _after in COMPRESSION:
        op.execute(f"SELECT remove_compression_policy('{table}', if_exists => TRUE)")
    bind = op.get_bind()
    Base.metadata.drop_all(bind)
