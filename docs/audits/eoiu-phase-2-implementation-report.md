# EOIU Phase 2 — Early launch and smart money intelligence

Status: COMPLETED  
Date: 2026-12-31

## Changes implemented

LaunchHunter, SmartMoneyMapper, and WhaleTracker were added as deterministic services on the existing MCIE, HTIS, and WIE engines. No second agent ecosystem or execution pipeline was created.

- LaunchHunter ranks persisted launches by observed age, refreshes insert-only launch rows, and records hunt candidates.
- Ingestion now includes Pump.fun newest coins, an additional Raydium liquidity-sorted pool page, and a larger DexScreener profile batch covering EVM profiles already returned by the provider.
- SmartMoneyMapper qualifies HTIS wallets with the existing fail-closed rules, verifies independence from WIE relationships and clusters, scores cluster profitability, and writes consensus signals.
- Three or more independent profitable wallets set `action=investigate` and `auto_trade=false`.
- WhaleTracker snapshots non-infrastructure holders at or above 1% share and records accumulation, distribution, exits, and concentration snapshots.
- MSE cluster-risk matching now uses WIE cluster types that actually persist.

## Files modified

See the Phase 2 commit. New packages: `backend/src/mtip/intel/`, `backend/src/mtip/db/models/intel.py`, `backend/src/mtip/api/routes/intel.py`.

## Tests executed

- Backend pytest: 234 passed, 5 skipped
- Ruff and mypy passed
- Alembic head: `0018_eoiu_phase2_intelligence`
- Frontend lint, typecheck, unit tests (15), and production build passed

## Acceptance criteria

| Criterion | Result |
|---|---|
| Identify emerging tokens | LaunchHunter ranks observed launches; ingestion coverage widened |
| Reconstruct wallet activity | Existing HTIS reconstruction remains the source of truth |
| Distinguish independent consensus from coordinated activity | Independence uses WIE evidence; coordinated clusters do not count as independent consensus |
| Consensus does not auto-trade | `auto_trade` is always false |

## Remaining defects

- EVM wallet history and MCIE screening remain blocked.
- HTIS coverage limits still constrain how many wallets can qualify.
- Whale events require persisted `token_holders` rows from MCIE assessments.
- Live provider newest-mint feeds can fail closed without inventing launches.
