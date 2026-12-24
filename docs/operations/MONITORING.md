# Monitoring

## Probes

- `GET /health` — process liveness and version
- `GET /ready` — database, Redis, and bus readiness
- `GET /metrics` — Prometheus metrics
- Compose health checks on every long-running service

## Application health

- Worker Redis heartbeats, including `mtip:deployment:heartbeat` and `mtip:signer:ready`
- `GET /api/v1/aal/health`
- `GET /api/v1/system/status` and `/subsystems`
- `GET /api/v1/deployment/readiness`
- `GET /api/v1/deployment/dlq`
- `GET /api/v1/deployment/reconciliation`
- `GET /api/v1/deployment/rpc`
- `GET /api/v1/integrity`

## Alerts

AAL deduplicates security, trading, agent, risk, and transaction alerts. Dashboard and `/api/v1/aal/ws` stream status. Telegram stays `unconfigured` until credentials exist. A sent receipt requires a provider message id.

## Current maturity

24/7 monitoring is operational. The latest acceptance snapshot reported AAL health `ok` and 0 stale required workers.
