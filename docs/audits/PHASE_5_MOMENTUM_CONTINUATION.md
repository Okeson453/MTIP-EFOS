# Phase 5 — Momentum continuation and position optimization

Date: 2026-12-31  
Stack parent: Phase 4 adaptive profit, PR [#22](https://github.com/Okeson453/MTIP-EFOS/pull/22)  
Phase 4 was still open when this phase started.

A momentum score is not a trading strategy. Phase 5 is not marked complete: the full live decision lifecycle is not verified.

## Architecture

The momentum worker reads persisted token-performance bars, Pump.fun trades, whale events, wallet-cluster membership, holder snapshots, lifecycle assessments, adversarial verdicts, wallet reliability, opportunity rankings, executable sell quotes, and open positions. It writes `momentum_continuation_assessments`, `momentum_decision_events`, and `momentum_outcome_reviews`.

The Phase 4 profit engine reads the latest continuation classification, structure, volume acceleration, and liquidity state. Trailing protection can tighten and does not loosen. Paper exits still flow through the existing profit state and position manager. Copy-trading exits use the continuation assessment independently of the source wallet. MAE facts include the classification and keep `momentum_authorizes_trade=false`. RME remains the trade authorizer.

Specialists, copy trading, profit capture, and momentum continuation cannot authorize trades.

## Scoring

Weights are configurable defaults. They are not presented as statistically proven. Missing or stale factors reduce the score and cap confidence. Stale price data caps confidence at 0.35. Calibration against later bars is recorded. Live parameters are not auto-changed from a small sample.

A HOLD recommendation requires more than a rising displayed price. Strong continuation also requires organic buying pressure, healthy liquidity, higher-high structure, fresh data, and no distribution or adversarial warning.

## Market data and timeframes

Requested intervals are 15s, 30s, 1m, 3m, 5m, 15m, and 1h. An interval is supported only when the observed bar resolution is at least that fine. Supported intervals are resampled from persisted bars. Coarser public data leaves the finer intervals unavailable.

Pump.fun trade volume is stored in native lamports. USD-normalized buy volume stays unavailable until a USD conversion is persisted.

## Liquidity

Exit capacity uses a fresh executable sell quote, pool liquidity, and the configured slippage limit. Displayed marks are not used. Liquidity deterioration reduces continuation confidence. Severe withdrawal or an unexecutable exit is treated as critical market failure.

## Decision examples

These examples are produced by the deterministic rules, not by a live book.

| Case | Evidence | Result |
|---|---|---|
| Strong continuation | Score 0.80, upward structure, organic buying, healthy liquidity, fresh data | HOLD |
| Moderate weakening after +15% | Score at least 0.50, upward or flat direction, negative acceleration | PARTIAL_EXIT evaluation |
| Exhaustion | Rejected high or sell-dominant imbalance | PARTIAL_EXIT |
| Confirmed reversal | Down direction, more sells than buys, whale distribution | FULL_EXIT |
| Critical failure | MCIE reject or unexecutable exit | EMERGENCY_REVIEW |
| Hold beyond 20 minutes | Strong continuation at 1,500 seconds | HOLD remains allowed |
| Exit before 20 minutes | Bearish reversal at 45 seconds | FULL_EXIT |
| Re-entry after a prior profit | Fresh quote present, momentum reassessment failed | Re-entry blocked |
| Copy divergence | Source wallet exited, MTIP continuation still HOLD | Divergence recorded |

## Historical replay and shadow comparison

Outcome reviews compare a decision with the next persisted bar when that bar exists. Shadow comparison records the continuation decision against a baseline full exit. Neither path changes live parameters. A populated replay database was not available in this environment, so historical replay and shadow comparison remain PARTIAL.

## Capability classification

| Capability | Status |
|---|---|
| Multi-timeframe support checks | VERIFIED |
| Data freshness validation | VERIFIED |
| Buying and selling pressure | VERIFIED |
| Volume acceleration | VERIFIED |
| Higher-high / higher-low structure | VERIFIED |
| Whale independence check | VERIFIED |
| Wallet-cluster evidence | PARTIAL |
| Liquidity deterioration | VERIFIED |
| Executable exit capacity | VERIFIED |
| Missing-data confidence penalty | VERIFIED |
| Strong continuation HOLD | VERIFIED |
| Moderate momentum partial evaluation | VERIFIED |
| Exhaustion profit protection | VERIFIED |
| Reversal FULL_EXIT | VERIFIED |
| Critical failure emergency review | VERIFIED |
| Hold beyond 20 minutes | VERIFIED |
| Exit before 20 minutes | VERIFIED |
| Trailing protection monotonic | VERIFIED |
| Re-entry fail-closed rules | VERIFIED |
| Duplicate re-entry prevention | VERIFIED |
| Copy independent momentum evaluation | VERIFIED |
| Source-wallet divergence recording | VERIFIED |
| Historical momentum decision review | PARTIAL |
| Dashboard | PARTIAL |
| Live worker cycle against a database | PARTIAL |
| Live execution | BLOCKED |

Wallet-cluster joins depend on persisted wallet and cluster membership. The dashboard reads backend state only and does not invent charts.

## Verification

- Backend ruff and mypy passed.
- `backend/tests/test_phase5_momentum.py` passed, including timeframe support, pressure, whale independence, exit capacity, missing-data penalties, HOLD/PARTIAL/FULL/emergency states, 20-minute holding rules, trailing monotonicity, re-entry, copy divergence, and outcome review.
- Local full pytest: 276 passed, 37 skipped, 1 failed because Kafka/Redpanda at localhost:19092 was unreachable. That failure is environmental.
- Frontend lint, typecheck, unit tests, and production build passed. `/momentum` is included in the build.
- Alembic upgrade was not run here because Postgres was unavailable.

## Remaining blockers

- Phase 4 acceptance is still waiting on CI and merge.
- Public bar resolution may be coarser than 15 seconds.
- USD volume normalization is unavailable for native Pump.fun trade sizes.
- Replay and shadow comparisons need a populated database.
- Live exits remain blocked.

## Deployment

1. Stack on or merge Phase 4.
2. `alembic upgrade head` to `0031_momentum_continuation`.
3. Start `momentum` or `python -m mtip.workers.momentum`.
4. Inspect `GET /api/v1/momentum/status`.
5. Keep trading mode on paper.
