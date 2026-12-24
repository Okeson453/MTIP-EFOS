# MTIP production deployment runbook

Paper mode is the safe default. Live broadcast stays fail-closed until the owner completes the activation ceremony with real credentials, MFA, and a ready isolated signer. This runbook never instructs operators to fabricate keys, fills, or PnL.

## 1. Production bring-up

1. Copy `.env.production.example` to `.env.production` and replace every `CHANGE_ME` value.
2. Keep `MTIP_TRADING_MODE=paper`, `MTIP_LIVE_TRADING_ENABLED=false`, and `MTIP_SIGNER_ENABLED=false` until the live-activation checklist is complete.
3. Validate configuration:

```bash
docker compose -f docker-compose.prod.yml --env-file .env.production config
```

4. Start the stack:

```bash
docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build
```

5. Confirm health:

```bash
curl -fsS http://127.0.0.1:8000/health
curl -fsS http://127.0.0.1:8000/ready
curl -fsS http://127.0.0.1:8000/api/v1/deployment/readiness
```

Services restart automatically, shut down on `SIGTERM`, and resume from persisted mode, ledgers, and checkpoints after restart.

## 2. Key and signer provisioning

1. Generate trading keys offline. Never place private keys or seed phrases in API, agent, Grok, or dashboard configuration.
2. Load keys only into the isolated signer (`MTIP_SIGNER_SOLANA_KEY`, `MTIP_SIGNER_EVM_KEY`, optional `MTIP_SIGNER_KEYSTORE_SECRET`).
3. Set `MTIP_SIGNER_ENABLED=true` and a strong `MTIP_SIGNER_INTERNAL_TOKEN`.
4. Confirm `GET /api/v1/rme/signer` reports `keys_exposed=false` and a ready heartbeat.
5. Register the public trading address as an active `signing_key_refs` row with `purpose=trading`.

Agents cannot sign, cannot read raw private keys, and cannot withdraw treasury funds.

## 3. Live activation checklist

Complete every item before requesting live mode:

- Owner TOTP MFA enrolled and confirmed
- `MTIP_LIVE_TRADING_ENABLED=true`
- Isolated signer enabled, heartbeat fresh, and `mtip:signer:ready=ready`
- Active authorized trading wallet key present
- Owner-configured live capital (`live_capital_usd`)
- RME limits active
- Market-data integrity reliable
- Worker heartbeats fresh, including deployment, RME, MLE, ingestion, and signer
- Supported chains and strategies reviewed
- Emergency policy set to `hold` or `flatten`
- Withdrawals restricted and treasury signing blocked

Activation ceremony:

1. `GET /api/v1/deployment/readiness` must report the remaining blockers honestly.
2. Owner authenticates, supplies a current MFA code, and posts `confirmation=ACTIVATE LIVE TRADING` to `POST /api/v1/deployment/activate-live`.
3. If any readiness check fails, live mode stays blocked and the current mode remains paper or emergency suspension.

After activation, autonomous trading proceeds without per-trade manual approval. RME authorization and isolated signing remain independent.

## 4. Secrets rotation

1. Enroll MFA if it is not already enabled.
2. Store rotatable operational credentials through `POST /api/v1/security/vault`. Values are encrypted and never returned.
3. Call `POST /api/v1/security/secrets/rotate` with a current MFA code.
4. Rotate environment secrets out of band: `MTIP_SECRET_KEY`, database passwords, signer internal token, and provider API keys.
5. Restart affected services and confirm `/ready`.

Never paste rotated secret values into tickets, dashboards, or logs.

## 5. Emergency suspension

1. Owner posts `POST /api/v1/rme/emergency` with a reason. If MFA is enrolled, include the current TOTP code.
2. New entries halt. Eligible pending orders cancel. Open positions follow the configured emergency policy.
3. Confirm audit-chain verification at `GET /api/v1/aal/audit/verify`. Concurrent writers serialize on a transaction lock so the chain cannot fork.
4. Reset only after the incident is contained: `POST /api/v1/rme/emergency/reset`, then return to paper unless live readiness still passes.

## 6. Backup and restore

Backup:

```bash
docker compose -f docker-compose.prod.yml exec postgres \
  pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB" > mtip-$(date -u +%Y%m%dT%H%M%SZ).sql
docker compose -f docker-compose.prod.yml exec redis redis-cli BGSAVE
```

Restore:

1. Stop writers (`backend` and workers).
2. Restore PostgreSQL from the dump.
3. Restore Redis AOF/RDB if queue or heartbeat state must be recovered.
4. Start the stack and confirm Alembic is at `0013_phase15_deployment`.
5. Run `POST /api/v1/deployment/reconcile` and inspect `GET /api/v1/deployment/dlq`.

## 7. 24/7 monitoring and recovery

Watch:

- `/health` and `/ready`
- Worker heartbeats, including `mtip:deployment:heartbeat`
- `GET /api/v1/deployment/readiness`
- `GET /api/v1/deployment/dlq` and replay pending records after the root cause is fixed
- `GET /api/v1/deployment/reconciliation`
- RPC failover status at `GET /api/v1/deployment/rpc`
- AAL alerts and Telegram delivery, which stays `unconfigured` until credentials exist

If market data becomes unreliable, new entries stay blocked. Outages must not leave the portfolio unmanaged: the deployment worker reconciles live orders against receipts, persists dead-letter events, and records readiness after restart.

## 8. Rollback

1. Trigger emergency suspension.
2. Return to paper mode.
3. Set `MTIP_LIVE_TRADING_ENABLED=false` and `MTIP_SIGNER_ENABLED=false` if signing must stop.
4. Keep transaction records and audit history. Do not invent replacement fills.
