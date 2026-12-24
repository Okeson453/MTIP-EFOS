# Testing guide

Tests do not require live signing keys, funded wallets, or a configured Grok key.

## Categories

| Category | Location | Requirements |
|---|---|---|
| Backend unit | `backend/tests/test_*` without integration marker | Python env; some tests still open local services if present |
| Backend integration | `@pytest.mark.integration` | TimescaleDB, Redis, Redpanda on localhost |
| Live providers | `@pytest.mark.live` | `MTIP_LIVE_PROVIDER_TESTS=1` |
| Frontend unit | `frontend/tests/*.test.mjs` | Node 22 |
| Browser E2E | `frontend/e2e/*.spec.mjs` | Running stack and Google Chrome |

`backend/tests/conftest.py` sets test defaults, including a non-production secret and `dev-only-owner-password`. Those values are fixtures, not production credentials.

## Commands

```bash
make lint
make typecheck
make test
make e2e
make build
```

Backend:

```bash
cd backend
. .venv/bin/activate
ruff check src tests
ruff format --check src tests
mypy src
pytest -q
```

Frontend:

```bash
cd frontend
npm run lint
npm run typecheck
npm run test
npm run build
npm run test:e2e
```

Playwright uses `channel: "chrome"` and `baseURL` `http://localhost:3000` unless `MTIP_E2E_BASE_URL` is set.

## Isolation rules

- Do not point tests at production databases
- Do not enable the signer or live trading for the default suite
- Do not require `MTIP_XAI_API_KEY`
- Live provider tests stay opt-in
- Paper, shadow, and simulated assertions must keep book labels
- Phase 14 live-row assertions skip when a fresh database has no ingested tokens, pairs, or launches
- Restart persistence skips when the Compose API is not reachable

## CI

`.github/workflows/ci.yml` runs backend lint/typecheck/migrate/pytest, frontend lint/typecheck/test/build, Compose config, Alembic head check, Markdown link check, secret scan, and dependency scans.
