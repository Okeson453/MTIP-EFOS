# Phase 3 — Smart-money discovery, wallet qualification, and copy trading

Date: 2026-12-31  
Stack parent: Phase 2 specialist intelligence on `cursor/phase-2-specialist-intelligence-3e7e`  
Phase 2 PR #20 was open and mergeable when this phase started. Phase 2 CI had not reported a completed result in this environment.

A simulated or paper copy fill does not prove live copy execution.

Statuses: **VERIFIED**, **PARTIAL**, **MISSING**, **BLOCKED**.

## Capability classification

| Capability | Status | Evidence |
|---|---|---|
| Wallet discovery from Pump.fun trades and existing wallets | PARTIAL | Worker reads persisted Pump.fun trades; live RPC subscribe is still polling from earlier phases |
| Established vs emerging classification | VERIFIED | Unit tests distinguish one trade, emerging samples, and established history |
| History reconstruction | PARTIAL | HTIS reconstruction reused; transfers no longer open priced trading lots |
| Realized PnL and fee adjustment | VERIFIED | HTIS metrics subtract fees; tests cover fee-aware realized PnL |
| Transfer exclusion from trading profit | VERIFIED | Transfer-in lots stay unpriced; transfer-out closes without proceeds |
| Reliability score with evidence and confidence | VERIFIED | Multi-metric qualification; emerging wallets stay lower confidence |
| Monitoring buys, partial sells, full exits | VERIFIED | Position-change detector tests |
| Duplicate source events | PARTIAL | Idempotency keys on signature/mint/wallet/side; DB uniqueness needs CI |
| Direct copy mode | PARTIAL | Rules tested; execution depends on RME approval and observed paper bars |
| Intelligent copy mode | PARTIAL | Default mode; independent token/momentum/reliability gates tested |
| Consensus copy mode | VERIFIED | Clustered wallets fail the independence check in unit tests |
| Stale signal and entry-price deviation | VERIFIED | Unit tests reject stale and worse follower prices |
| Follower-specific sizing | VERIFIED | Size never copies the source wallet quantity |
| Independent risk authorization | PARTIAL | Copy orders create `pending_risk` proposals; RME remains the approver |
| Existing Executor path | PARTIAL | Paper fills use HRE observed-bar simulation after approval; live MLE remains blocked |
| Source vs follower attribution | PARTIAL | Paper entry attribution is recorded; closed follower PnL needs a completed paper exit |
| Failed transactions | PARTIAL | Failed fills mark the copy order failed; live failure path is blocked with live execution |
| API authentication | PARTIAL | Routes sit behind the default-deny API policy; config writes require `config:write` |
| Frontend copy-trading state | PARTIAL | `/copytrade` reads backend status only |
| Migrations | PARTIAL | `0029_copy_trading` added; local Postgres was unavailable |
| Live copy execution | BLOCKED | Live broadcast and signer gates remain fail-closed |

## Files created

- `backend/src/mtip/copytrade/engines.py`
- `backend/src/mtip/copytrade/engine.py`
- `backend/src/mtip/db/models/copytrade.py`
- `backend/src/mtip/workers/copytrade.py`
- `backend/src/mtip/api/routes/copytrade.py`
- `backend/alembic/versions/0029_copy_trading.py`
- `backend/tests/test_phase3_copytrade.py`
- `frontend/src/app/copytrade/page.tsx`
- `docs/audits/PHASE_3_COPY_TRADING.md`

## Modules reused

HTIS reconstruction and metrics, WIE relationships and clusters, Pump.fun trades, MCIE reports, adversarial assessments, momentum forecasts, CapitalEfficiency allocation, RME proposal authorization, HRE paper fill simulation, MAE fact enrichment, wallet detail pages.

## Remaining blockers

- Phase 2 acceptance is still waiting on CI and a live migration run.
- Copying is disabled until an operator enables the persisted config.
- Paper capital must be configured before sizing can succeed.
- Public holder concentration and sell quotes are often unverified, which fail-closes entries.
- Live copy execution is blocked.
- Wallet monitoring uses persisted Pump.fun trades, not a long-lived `logsSubscribe` feed.

## Deployment

1. Merge or stack on Phase 2 so specialist tables and 7-day wallet windows exist.
2. `alembic upgrade head` to `0029_copy_trading`.
3. Start `copytrade` or `python -m mtip.workers.copytrade`.
4. Authenticate and inspect `GET /api/v1/copytrade/status`.
5. Enable copy config only after paper capital and RME are ready.
6. Keep trading mode on paper.
