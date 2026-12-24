# Disaster recovery

## Scope

Loss of a container is recovered by Compose restart. Loss of database or Redis state requires backup restore.

## Procedure

1. Suspend new trading activity if the stack is partially up.
2. Restore TimescaleDB from the latest dump.
3. Restore Redis if heartbeat or queue recovery is required.
4. Start Compose and confirm Alembic head `0013_phase15_deployment`.
5. Confirm worker heartbeats and ingestion checkpoints.
6. Run deployment reconciliation and inspect the DLQ.
7. Verify the audit chain.
8. Remain in paper mode until an owner explicitly re-evaluates live readiness.

## Data that must not be invented

If a fill, receipt, or price cannot be restored from backup or chain evidence, it stays missing. Operators do not recreate live PnL from paper or shadow books.

Backup commands: [`docs/database/BACKUP_AND_RECOVERY.md`](../database/BACKUP_AND_RECOVERY.md).
