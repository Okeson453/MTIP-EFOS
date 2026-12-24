# Backup and recovery

## Backup

```bash
docker compose exec postgres \
  pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB" > mtip-$(date -u +%Y%m%dT%H%M%SZ).sql
docker compose exec redis redis-cli BGSAVE
```

Production uses `docker-compose.prod.yml` and the same logical commands.

## Restore

1. Stop writers: backend and workers.
2. Restore PostgreSQL from the dump.
3. Restore Redis AOF/RDB if heartbeat or queue state must be recovered.
4. Start the stack and confirm Alembic is at `0013_phase15_deployment`.
5. Run `POST /api/v1/deployment/reconcile` and inspect `GET /api/v1/deployment/dlq`.
6. Verify the audit chain.

## What recovery must preserve

Tokens, pairs, wallets, paper ledgers, audit history, mode, and checkpoints. Recovery never invents replacement fills, signatures, or PnL.

See also [`docs/operations/DISASTER_RECOVERY.md`](../operations/DISASTER_RECOVERY.md).
