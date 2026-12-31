# Phase 9 implementation report

Date: 2026-12-31  
Stack parent: Phase 8 multi-chain intelligence on `cursor/phase-8-multichain-intelligence-3e7e`

Phase 9 upgrades portfolio accounting, daily performance, capital allocation, and compounding on top of the existing paper book, TAE metrics, and RME reservations. It does not create a second cash ledger. Phase 9 is not marked complete.

## Inspection

| Capability | Status | Existing implementation |
|---|---|---|
| Paper cash, equity, and realized PnL | EXISTS | `hre.paper` reconstructs cash from fills and fees |
| TAE FIFO realized and unrealized books | EXISTS | `tae.metrics` and labelled TAE books |
| Atomic RME reservations | EXISTS | `rme.reservations` with `FOR UPDATE` |
| CapitalEfficiency sizing | NEEDS UPGRADE | Liquidity and gas-reserve math existed; specialist used a hardcoded liquidity assumption |
| RME paper capital base | NEEDS UPGRADE | Paper sizing used owner-configured starting capital |
| Start-of-day equity and daily return | MISSING | Added Phase 9 daily records with a UTC midnight cutoff |
| Portfolio cashflow classification | MISSING | Added cashflow records that never count as trading profit |
| Compounding policy | MISSING | Added realized-only compounding events |
| Daily +250% objective | MISSING | Configurable aspiration, never a trade trigger |
| Live fill PnL and live balance reconciliation | BLOCKED | Live trading remains fail-closed and verified live fills stay unavailable |

## Files changed

- `backend/src/mtip/capital/engines.py`
- `backend/src/mtip/capital/engine.py`
- `backend/src/mtip/db/models/capital.py`
- `backend/alembic/versions/0035_phase9_capital.py`
- `backend/src/mtip/workers/capital.py`
- `backend/src/mtip/api/routes/capital.py`
- `backend/src/mtip/rme/exposure.py`
- `backend/src/mtip/intel/coordinator.py`
- `backend/src/mtip/mae/persist.py`
- `frontend/src/app/portfolio/page.tsx`
- `backend/tests/test_phase9_capital.py`

## Migration

`0035_phase9_capital` revises `0034_phase8_multichain`.

## API routes

- `GET /api/v1/capital/status`
- `GET /api/v1/capital/portfolio`
- `GET /api/v1/capital/daily`
- `GET /api/v1/capital/pnl`
- `GET /api/v1/capital/allocation`
- `GET /api/v1/capital/exposure`
- `GET /api/v1/capital/attribution`
- `POST /api/v1/capital/cashflows`
- `POST /api/v1/capital/reservations`
- `POST /api/v1/capital/reservations/release`
- `POST /api/v1/capital/compounding`

Write routes require authentication and `config:write`. Compounding configuration also requires `AUTHORIZE_COMPOUNDING_CONFIG`.

## Limitations

- Paper capital remains unconfigured until `MTIP_PAPER_CAPITAL_USD` is set, and accounting stays unavailable in that case.
- Live wallet reconciliation stays unavailable while live fills and complete chain balances are unverified.
- Failed paper fills without a recorded fee leave failed-cost totals unavailable.
- Chain and copied-wallet attribution remain empty until those identifiers are present on closed lots.
