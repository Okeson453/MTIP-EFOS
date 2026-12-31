# Phase 6 acceptance test report

Phase 6 is not marked complete. The items below record what was verified in this environment.

| Acceptance item | Status | Evidence |
|---|---|---|
| Real market data feeds the engine | PARTIAL | Engine reads persisted bars, trades, holders, whales, and quotes; live worker cycle against Postgres was not run here |
| Momentum classifications persisted | PARTIAL | Tables and worker exist; local database unavailable |
| Lifecycle transitions persisted | PARTIAL | Transition table and engine exist; local database unavailable |
| Prediction confidence calculated | VERIFIED | Unit tests |
| Missing data handled safely | VERIFIED | Confidence falls when factors are missing or unverified |
| Liquidity deterioration detected | VERIFIED | Alerts and lifecycle rules |
| Predictions evaluated against later outcomes | PARTIAL | Outcome evaluator implemented; no populated replay set |
| MAE agents receive structured outputs | VERIFIED | Facts include `phase6_mae` payloads |
| Risk authorization remains mandatory | VERIFIED | Recommendations set `authorizes_trade=false` |
| APIs and frontend display persisted results | PARTIAL | Routes and `/market/predictive` read backend state; live populated API not demonstrated |
| Unit tests | VERIFIED | `backend/tests/test_phase6_predict.py` |
| Integration and full CI | PARTIAL | Local Kafka/Postgres unavailable; CI pending |

## Test commands

- `ruff check src tests`
- `mypy src`
- `pytest -q tests/test_phase6_predict.py`
- Local full pytest: 280 passed, 37 skipped, 1 failed because Kafka/Redpanda was unreachable
- Frontend lint, typecheck, unit tests, and build

## Outstanding blockers

- Alembic upgrade on TimescaleDB, including the wallet-window constraint fix
- Historical replay sample large enough to validate the model
- Live execution remains blocked
