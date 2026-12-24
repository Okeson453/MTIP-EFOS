# Deployment

## Local

```bash
cp .env.example .env
docker compose up -d --build
curl -fsS http://127.0.0.1:8000/health
curl -fsS http://127.0.0.1:8000/ready
```

## Production

Follow [`docs/deployment/production-deployment-runbook.md`](../deployment/production-deployment-runbook.md).

```bash
cp .env.production.example .env.production
docker compose -f docker-compose.prod.yml --env-file .env.production config
docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build
```

Production Compose uses `restart: always`, resource limits, and health checks. Fresh deployments stay in paper mode with live trading and the signer disabled.

## Live activation

Live mode is not the default and is currently blocked in the verified environment. Activation requires every readiness check, owner MFA, and `ACTIVATE LIVE TRADING`. If any check fails, mode stays paper or emergency suspension.

## Rollback

1. Trigger emergency suspension.
2. Return to paper mode.
3. Set `MTIP_LIVE_TRADING_ENABLED=false` and `MTIP_SIGNER_ENABLED=false` if signing must stop.
4. Keep transaction records and audit history.
