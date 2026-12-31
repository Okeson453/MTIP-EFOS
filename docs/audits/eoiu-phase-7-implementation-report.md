# EOIU Phase 7 — Adaptive multi-strategy trading

Status: COMPLETED  
Date: 2026-12-31

## Changes implemented

MSE now selects strategies from the validated Solana regime instead of evaluating every family as an entry candidate.

- Added Chase the High, Catch the Falling Knife, Short the Hype, and Short the Breakdown.
- Unknown, low-liquidity, and crash-stress regimes select no new entries.
- Short families stay blocked on current spot venues. Spot execution is not treated as a short.
- Paper entries use a regime-selected family. Live execution still requires the existing authorization gates.
- Historical backtests refuse to invent short PnL when short exposure is unsupported.
- Regime classification uses Solana observations only, so other chains do not relabel the Solana regime.

## Acceptance

MTIP selects strategies according to validated market conditions rather than blindly executing every available strategy.

## Verification

- Backend pytest: 253 passed, 5 skipped
- Ruff and mypy passed
- Alembic head after this phase: `0023_eoiu_phase7_strategies`
