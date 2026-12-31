# Phase 12 deployment runbook

This runbook does not authorize deployment or live trading. Do not deploy without explicit owner authorization.

## Safe defaults

Keep these values until a separate live-activation review:

- `MTIP_TRADING_MODE=paper`
- `MTIP_LIVE_TRADING_ENABLED=false`
- `MTIP_SIGNER_ENABLED=false`

Paper capital must be explicit. Set `MTIP_PAPER_CAPITAL_USD` and confirm `risk_config.paper_capital_usd`. If the database value is null, RME falls back to the environment value. If the database value is set, it overrides the environment.

## Preflight

1. Confirm one Alembic head: `0036_phase10_security`.
2. Run backend lint, mypy, and pytest.
3. Run frontend lint, typecheck, tests, and build.
4. Run `scripts/secret_scan.py` and `scripts/dependency_scan.py` in an environment that contains the application dependencies.
5. Confirm `/health` and `/ready`.
6. Confirm `/api/v1/deployment/readiness` remains not ready while live gates are closed.
7. Confirm paper, shadow, and live labels stay separate.

Production Compose validation requires Docker Compose:

```bash
docker compose -f docker-compose.prod.yml --env-file .env.production config
```

This Phase 12 environment could not run that command.

## Bring-up order

1. Start Postgres, Redis, and Redpanda.
2. Apply migrations.
3. Start the API.
4. Start workers, including HRE, capital, and RME.
5. Start the frontend.
6. Sign in. If MFA is enrolled, complete TOTP through `/api/session/mfa`.
7. Confirm paper cash reconciles to the capital snapshot before any paper observation.

## Emergency

Owner `POST /api/v1/rme/emergency` suspends new entries. Reset with `POST /api/v1/rme/emergency/reset`. Reset returns to paper unless live readiness independently passes. This Phase 12 run triggered emergency and reset it. Mode was paper afterward.

## Live activation

Do not activate live mode from this runbook. Live activation requires owner authorization, MFA, signer readiness, wallet key registration, live capital, and chain readiness. Those gates were closed.

## Recovery notes

- Redis or Postgres loss makes `/ready` return 503.
- Restart the dependency, then confirm `/ready` and worker heartbeats.
- Do not resubmit a transaction whose broadcast status is uncertain.
- Do not treat paper or shadow PnL as live profit.

## Rollback

Return mode to paper, keep live flags false, and restore the previous release. Do not overwrite production secrets as part of rollback.
