# EOIU Phase 8 — Dynamic capital and profit management

Status: COMPLETED  
Date: 2026-12-31

## Changes implemented

ExitOptimizer and CapitalEfficiency extend RME and the paper book.

- Position size is capped by observed liquidity and reduced when observed volatility is high. Missing volatility stays unverified.
- A gas reserve must remain after a new allocation. The `$20` experiment book keeps its existing `$8` protected reserve.
- Additional entries are rejected when correlated exposure is unverified.
- Partial profit-taking uses observed prices. Recovered capital is recorded from fills.
- Each paper position receives an allocation record and a reconciled exit status.

## Acceptance

Every position has an auditable allocation and a reconciled exit. Live broadcast remains gated.

## Verification

- Backend pytest: 253 passed, 5 skipped
- Ruff and mypy passed
- Alembic head: `0024_eoiu_phase8_capital`
- Frontend lint, typecheck, unit tests, and production build passed
