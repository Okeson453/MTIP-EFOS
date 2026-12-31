# Phase 4 — Adaptive profit capture and dynamic position management

Date: 2026-12-31  
Baseline: `main` after Phase 3 merge `9ae6402`  
Phase 3 remaining limits stay documented in `docs/audits/PHASE_3_COPY_TRADING.md`.

A paper decision or simulated fill is not live exit execution. Displayed token marks are not treated as executable proceeds.

## Capability classification

| Capability | Status | Evidence |
|---|---|---|
| +5/+10/+15 evaluation bands | VERIFIED | Unit tests; bands are not unconditional sells |
| Hold above +15% when momentum is strong | VERIFIED | Unit test holds at +16% and after 60 minutes |
| Exit before +5% when thesis fails | VERIFIED | Unit test |
| Partial profit-taking and remaining cost basis | VERIFIED | Unit tests |
| Net PnL from executable quotes, fees, and slippage inputs | PARTIAL | Engine requires quote proceeds; live Jupiter quotes depend on provider availability |
| Mark price not used as realizable PnL | VERIFIED | Quote helper refuses marks |
| Volatility-adjusted trailing | VERIFIED | Calm vs volatile trail percentages differ |
| Momentum continuation and weakening | VERIFIED | HOLD vs PARTIAL_EXIT tests |
| Safety override of HOLD | VERIFIED | Security failure forces FULL_EXIT |
| No mandatory 20-minute hold | VERIFIED | Hold seconds are recorded only |
| Copy-trading divergence | PARTIAL | Intelligent hold-after-source-exit rule tested; live copy exits blocked |
| Position state machine | VERIFIED | Illegal transitions rejected |
| Duplicate exits | PARTIAL | Paper pending-token guard reused; concurrent live exits blocked with live execution |
| Balance reconciliation | PARTIAL | Paper fills update remaining quantity; on-chain balances are not read in this environment |
| Capital recycling after confirmed exit | PARTIAL | Release requires recovered capital and prevents duplicate full release |
| Failed exit recovery state | PARTIAL | EXIT_FAILED and RECOVERY_REQUIRED exist; live recovery is blocked |
| Dashboard | PARTIAL | `/profit` reads backend state only |
| Migrations | PARTIAL | `0030_adaptive_profit` added; local Postgres unavailable |
| Live exit execution | BLOCKED | Signer and live broadcast remain fail-closed |

## Files created

- `backend/src/mtip/profit/engines.py`
- `backend/src/mtip/profit/engine.py`
- `backend/src/mtip/db/models/profit.py`
- `backend/src/mtip/workers/profit.py`
- `backend/src/mtip/api/routes/profit.py`
- `backend/alembic/versions/0030_adaptive_profit.py`
- `backend/tests/test_phase4_profit.py`
- `frontend/src/app/profit/page.tsx`
- `docs/audits/PHASE_4_ADAPTIVE_PROFIT.md`

## Remaining blockers

- Phase 3 merged, but live copy execution and public quote coverage remain partial or blocked.
- Jupiter sell quotes can be rate-limited or unavailable; missing quotes flag RECOVERY_REQUIRED.
- Token decimals are required to size a raw sell quote.
- On-chain balance reconciliation and live exits remain blocked.
- Execution latency was not measured against a live database in this environment.

## Deployment

1. Deploy from `main` after Phase 3.
2. `alembic upgrade head` to `0030_adaptive_profit`.
3. Start `profit` or `python -m mtip.workers.profit`.
4. Inspect `GET /api/v1/profit/status`.
5. Keep trading mode on paper.
