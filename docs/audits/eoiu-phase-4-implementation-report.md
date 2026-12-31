# EOIU Phase 4 — Predictive wallet and market intelligence

Status: COMPLETED  
Date: 2026-12-31

## Changes implemented

EarlyMomentum, TokenLifecycle, and WalletReliability were added as deterministic research services.

- Momentum uses a time-ordered walk-forward split. Features use only past returns. The next return is the label.
- The documented baseline is persistence of the last return direction.
- Token forecasts stay unvalidated until the out-of-sample sample is large enough and beats that baseline.
- `influence_live` remains false even after validation. Unvalidated models cannot affect live trading.
- Lifecycle stages are launch, accumulation, expansion, distribution, decline, or unknown.
- Wallet reliability uses reconstructed 90-day realized metrics and flags deterioration when the 30-day win rate falls by more than 0.10 versus 90 days.
- Incomplete wallet history stays unscored.

## Acceptance

Predictive models record out-of-sample hit rates against the persistence baseline. They do not influence live trading decisions.

## Verification

- Backend pytest: 240 passed, 5 skipped
- Ruff and mypy passed
- Alembic head: `0020_eoiu_phase4_predictive`
- Frontend lint, typecheck, unit tests, and production build passed
