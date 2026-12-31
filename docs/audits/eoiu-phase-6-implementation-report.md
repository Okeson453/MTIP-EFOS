# EOIU Phase 6 — Adversarial market detection and execution protection

Status: COMPLETED  
Date: 2026-12-31

## Changes implemented

AdversarialDetector and MEVGuardian extend MCIE, WIE, MSE, and MLE.

- Wash trading reuses the existing MCIE pair-tape check. Unverified wash checks do not fabricate a wash flag.
- Artificial volume is flagged from high volume with very few holders or an artificial social verdict.
- Sybil risk uses probable or verified coordinated-trading and funding-cohort clusters.
- Liquidity manipulation uses observed liquidity-removal signals on the MCIE discovery record.
- High-risk tokens block opportunity scoring.
- MEVGuardian checks simulation, observed or configured slippage, liquidity, and sandwich exposure before signing.
- Missing liquidity stays unverified and rejects the transaction. Observed EVM price impact is not invented.
- Solana and EVM execution paths both persist a MEV assessment. Live broadcast remains gated.

## Acceptance

High-risk transactions are rejected before signing or broadcasting. Execution still respects configured slippage constraints.

## Verification

- Backend pytest: 246 passed, 5 skipped
- Ruff and mypy passed
- Alembic head: `0022_eoiu_phase6_protection`
- Frontend lint, typecheck, unit tests, and production build passed
