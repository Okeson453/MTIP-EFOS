# Screen completion register

Master tracking register for the MTIP UI/UX redesign. Phases 2–24 replaced the terminal with the Obsidian Signal shell and wired the redesigned routes to the existing backend contracts.

Status vocabulary:

| Field | Values |
|---|---|
| Redesign status | `implemented` when the screen is wired to the listed endpoints; `partial` when the route exists but a listed workflow has no backend contract or is only partly surfaced |
| Current coverage | Phase 1 baseline of the previous terminal |
| Breakpoints | `verified` after Playwright checks at 1440×900, 1024×768, and 390×844 |

Honesty constraints that every screen keeps: paper is the default; live signing and broadcast are blocked; Grok may be unset; paper/shadow/simulated results are never live profit; missing values stay unavailable, unverified, unconfigured, or insufficient_sample; Sui, Aptos, TON, and Tron stay reachability-only.

Honesty constraints that every later screen must keep: paper is the default; live signing and broadcast are blocked; Grok may be unset; paper/shadow/simulated results are never live profit; missing values stay unavailable, unverified, unconfigured, or insufficient_sample; Sui, Aptos, TON, and Tron stay reachability-only.

## Register summary

| Group | Screens | Redesign status | Current coverage |
|---|---|---|---|
| Executive Overview | 3 | implemented | partial |
| Market Intelligence | 9 | implemented or partial | partial |
| Wallet Intelligence & Clusters | 11 | implemented or partial | partial |
| Opportunity Intelligence | 3 | implemented or partial | partial |
| Six-Agent Command Center | 9 | implemented or partial | partial |
| Risk Governance | 7 | implemented | partial |
| Strategy Research & Backtesting | 5 | implemented or partial | partial |
| Paper Trading | 3 | implemented or partial | partial |
| Live Trading & Execution | 7 | implemented or partial | partial |
| Portfolio & Accounting | 5 | implemented or partial | partial |
| Multi-Chain & Providers | 4 | implemented | partial |
| Monitoring & Operations | 8 | implemented or partial | partial |
| Admin & Settings | 7 | implemented or partial | partial |
| Notifications, Search & Hidden Workflows | 15 | implemented or partial | mostly absent |
| Auth & System States | 8 | implemented | mostly absent |
| **Total** | **104** | **implemented or partial** | |

## Executive Overview

| ID | Screen | Current coverage | Current route | Primary endpoints | Redesign | Desktop | Tablet | Mobile |
|---|---|---|---|---|---|---|---|---|
| EO-01 | Executive overview | partial | `/` | `/health`, `/ready`, `/api/v1/system/status`, `/api/v1/system/subsystems`, `/api/v1/dashboard/status`, `WS /api/v1/dashboard/ws`, subsystem status GETs | implemented | verified | verified | verified |
| EO-02 | Cross-book snapshot | partial | `/` and `/portfolio` tiles | `/api/v1/tae/status`, `/api/v1/portfolio`, `/api/v1/chains/analytics` | implemented | verified | verified | verified |
| EO-03 | Operator action strip | partial | `RiskControls` on `/` | `/api/v1/rme/emergency`, `/api/v1/rme/mode/paper`, `/api/v1/deployment/activate-live` | implemented | verified | verified | verified |

## Market Intelligence

| ID | Screen | Current coverage | Current route | Primary endpoints | Redesign | Desktop | Tablet | Mobile |
|---|---|---|---|---|---|---|---|---|
| MI-01 | Live token scanner | partial | `/scanner` | `/api/v1/mcie/scanner`, `/api/v1/pairs`, `/api/v1/tokens` | implemented | verified | verified | verified |
| MI-02 | Token directory | absent | none | `/api/v1/tokens` | partial | verified | verified | verified |
| MI-03 | Token detail | partial | `/tokens/[address]` | `/api/v1/tokens/{address}`, `/api/v1/mcie/security/{mint}`, `/api/v1/wie/token-links` | partial | verified | verified | verified |
| MI-04 | Pair directory | partial | pair table on `/scanner` | `/api/v1/pairs` | implemented | verified | verified | verified |
| MI-05 | Pair detail | partial | `/pairs/[address]` | `/api/v1/pairs/{pair_address}` | partial | verified | verified | verified |
| MI-06 | Pool directory | absent | none | `/api/v1/pools` | implemented | verified | verified | verified |
| MI-07 | Pool detail | partial | pool block on pair detail | `/api/v1/pools`, `/api/v1/pairs/{pair_address}` | implemented | verified | verified | verified |
| MI-08 | New token launches | partial | `/launches` | `/api/v1/mcie/launches`, `/api/v1/launches` | implemented | verified | verified | verified |
| MI-09 | Token security intelligence | partial | `/security` | `/api/v1/mcie/security`, `/api/v1/mcie/security/{mint}`, `/api/v1/mcie/screening`, `/api/v1/mcie/signals`, `/api/v1/mcie/status` | implemented | verified | verified | verified |

## Wallet Intelligence & Clusters

| ID | Screen | Current coverage | Current route | Primary endpoints | Redesign | Desktop | Tablet | Mobile |
|---|---|---|---|---|---|---|---|---|
| WI-01 | Wallet intelligence home | partial | `/wallets` | `/api/v1/htis/wallets`, `/api/v1/htis/status`, `/api/v1/wie/clusters` | implemented | verified | verified | verified |
| WI-02 | Wallet detail | partial | `/wallets/[address]` | `/api/v1/htis/wallets/{address}`, `/api/v1/wie/wallets/{address}`, funding, reputation, tags, monitor, reconstruct | partial | verified | verified | verified |
| WI-03 | Smart-money tracker | partial | `/smart-money` | `/api/v1/htis/smart-money` | implemented | verified | verified | verified |
| WI-04 | Trader rankings | partial | `/traders` | `/api/v1/htis/rankings` | implemented | verified | verified | verified |
| WI-05 | Wallet onboarding | absent | none | `POST /api/v1/htis/wallets` | implemented | verified | verified | verified |
| WI-06 | Wallet import | absent | none | `POST /api/v1/htis/wallets/import` | partial | verified | verified | verified |
| WI-07 | Reconstruction jobs | absent | none | `/api/v1/htis/jobs`, `POST /api/v1/htis/wallets/{address}/reconstruct` | implemented | verified | verified | verified |
| WI-08 | Watchlists | absent | none | `/api/v1/htis/watchlists`, create, add member | partial | verified | verified | verified |
| WI-09 | Relationship graph | partial | `/graph` | `/api/v1/wie/graph`, `/api/v1/wie/clusters`, `/api/v1/wie/status`, `/api/v1/wie/token-links` | implemented | verified | verified | verified |
| WI-10 | Cluster detail | absent | none | `/api/v1/wie/clusters/{cluster_id}` | partial | verified | verified | verified |
| WI-11 | Funding relationships | absent | none | `/api/v1/wie/wallets/{address}/funding` | implemented | verified | verified | verified |

## Opportunity Intelligence

| ID | Screen | Current coverage | Current route | Primary endpoints | Redesign | Desktop | Tablet | Mobile |
|---|---|---|---|---|---|---|---|---|
| OI-01 | Opportunity board | partial | opportunity table on `/strategies` | `/api/v1/mse/opportunities`, `/api/v1/mse/regime`, `/api/v1/mse/status`, `/api/v1/mse/comparison` | implemented | verified | verified | verified |
| OI-02 | Opportunity detail and score history | absent | none | `/api/v1/mse/opportunities/{token_id}/history` | implemented | verified | verified | verified |
| OI-03 | Signal tape | partial | signals table on `/strategies` | `/api/v1/mse/signals`, `/api/v1/mcie/signals` | partial | verified | verified | verified |

## Six-Agent Command Center

| ID | Screen | Current coverage | Current route | Primary endpoints | Redesign | Desktop | Tablet | Mobile |
|---|---|---|---|---|---|---|---|---|
| AC-01 | Agent command center | partial | `/agents` | `/api/v1/mae/status`, `/api/v1/agents/status`, `/api/v1/mae/heartbeats`, `/api/v1/mae/costs`, `/api/v1/mae/decisions`, `/api/v1/mae/executions`, `/api/v1/mae/proposals`, `POST /api/v1/mae/runs` | partial | verified | verified | verified |
| AC-02 | Scout detail | absent | agent card only | MAE status, heartbeats, costs, decisions filtered to scout | implemented | verified | verified | verified |
| AC-03 | Filter detail | absent | agent card only | same, filter | implemented | verified | verified | verified |
| AC-04 | Analyst detail | absent | agent card only | same, analyst | implemented | verified | verified | verified |
| AC-05 | Risk agent detail | absent | agent card only | same, risk | implemented | verified | verified | verified |
| AC-06 | Executor detail | absent | agent card only | same, executor | implemented | verified | verified | verified |
| AC-07 | Logger detail | absent | agent card only | same, logger | implemented | verified | verified | verified |
| AC-08 | Decision detail | absent | none | `/api/v1/mae/decisions/{decision_id}` | partial | verified | verified | verified |
| AC-09 | Agent execution log | partial | executions table on `/agents` | `/api/v1/mae/executions` | implemented | verified | verified | verified |

## Risk Governance

| ID | Screen | Current coverage | Current route | Primary endpoints | Redesign | Desktop | Tablet | Mobile |
|---|---|---|---|---|---|---|---|---|
| RG-01 | Risk overview | partial | `/risk` | `/api/v1/rme/status`, `/api/v1/rme/mode`, `/api/v1/rme/exposure`, `/api/v1/deployment/readiness` | implemented | verified | verified | verified |
| RG-02 | Risk limits editor | partial | limits JSON on `/risk` and `/settings` | `/api/v1/rme/config`, `PUT /api/v1/rme/config` | implemented | verified | verified | verified |
| RG-03 | Exposure | partial | exposure tile | `/api/v1/rme/exposure`, `/api/v1/rme/status` | implemented | verified | verified | verified |
| RG-04 | Risk assessments and authorizations | partial | assessments table | `/api/v1/rme/assessments`, `/api/v1/rme/authorizations` | implemented | verified | verified | verified |
| RG-05 | Stops and trailing stops | partial | event tables on `/risk` | `/api/v1/rme/stops`, `/api/v1/rme/trailing` | implemented | verified | verified | verified |
| RG-06 | Emergency suspension | partial | `RiskControls` | `POST /api/v1/rme/emergency`, `POST /api/v1/rme/emergency/reset` | implemented | verified | verified | verified |
| RG-07 | Signer readiness | partial | signer tile on `/risk` | `/api/v1/rme/signer` | implemented | verified | verified | verified |

## Strategy Research & Backtesting

| ID | Screen | Current coverage | Current route | Primary endpoints | Redesign | Desktop | Tablet | Mobile |
|---|---|---|---|---|---|---|---|---|
| SR-01 | Strategy management | partial | `/strategies` | `/api/v1/mse/strategies`, comparison, regime, signals, `/api/v1/tae/attribution` | implemented | verified | verified | verified |
| SR-02 | Strategy detail and edit | absent | rule JSON only | `/api/v1/mse/strategies/{strategy_id}`, `PATCH /api/v1/mse/strategies/{strategy_id}` | partial | verified | verified | verified |
| SR-03 | Backtesting workspace | partial | `/backtesting` | `/api/v1/hre/status`, `/api/v1/hre/coverage`, `/api/v1/hre/backtests`, `/api/v1/hre/replays`, `POST /api/v1/hre/runs` | implemented | verified | verified | verified |
| SR-04 | Backtest detail | absent | none | `/api/v1/hre/backtests/{backtest_id}` | partial | verified | verified | verified |
| SR-05 | Replay detail | partial | replay table | `/api/v1/hre/replays` | implemented | verified | verified | verified |

## Paper Trading

| ID | Screen | Current coverage | Current route | Primary endpoints | Redesign | Desktop | Tablet | Mobile |
|---|---|---|---|---|---|---|---|---|
| PT-01 | Paper book | partial | `/paper` | `/api/v1/hre/paper`, `/api/v1/mle/positions`, `POST /api/v1/hre/paper/runs` | partial | verified | verified | verified |
| PT-02 | Shadow book | partial | shadow tables on `/paper` | `/api/v1/hre/shadow` | implemented | verified | verified | verified |
| PT-03 | Paper validation | absent | none | `POST /api/v1/hre/paper/validation` | implemented | verified | verified | verified |

## Live Trading & Execution

| ID | Screen | Current coverage | Current route | Primary endpoints | Redesign | Desktop | Tablet | Mobile |
|---|---|---|---|---|---|---|---|---|
| LT-01 | Autonomous trading desk | partial | `/trading` | `/api/v1/mae/status`, `/api/v1/mae/proposals`, `/api/v1/rme/status`, `/api/v1/mle/status` | implemented | verified | verified | verified |
| LT-02 | Live readiness and activation | partial | `LiveReadinessGate` and `RiskControls` | `/api/v1/deployment/readiness`, `/api/v1/mle/readiness`, `POST /api/v1/deployment/activate-live`, `POST /api/v1/rme/mode/live` | implemented | verified | verified | verified |
| LT-03 | Execution console | partial | quote preview on `/portfolio`; broadcast flag | `/api/v1/mle/quote`, `/api/v1/mle/venues`, `/api/v1/mle/attempts`, `/api/v1/mle/readiness`, `/api/v1/rme/signer`, `/api/v1/rme/authorizations`, `POST /api/v1/mle/execute`, `POST /api/v1/rme/sign` | partial | verified | verified | verified |
| LT-04 | Open positions | partial | `/positions` | `/api/v1/mle/positions`, `/api/v1/positions`, `/api/v1/mle/portfolio` | implemented | verified | verified | verified |
| LT-05 | Trade history | partial | `/history` | `/api/v1/mle/orders`, `/api/v1/mle/receipts`, `/api/v1/mle/attempts`, `/api/v1/orders`, `/api/v1/transactions`, `/api/v1/tae/costs` | implemented | verified | verified | verified |
| LT-06 | Trading wallets | absent | none | `/api/v1/wallets` | partial | verified | verified | verified |
| LT-07 | Execution reconciliation | absent | none | `/api/v1/mle/reconciliation` | partial | verified | verified | verified |

## Portfolio & Accounting

| ID | Screen | Current coverage | Current route | Primary endpoints | Redesign | Desktop | Tablet | Mobile |
|---|---|---|---|---|---|---|---|---|
| PA-01 | Portfolio books | partial | `/portfolio` | `/api/v1/portfolio`, `/api/v1/tae/status`, `/api/v1/tae/portfolio`, `/api/v1/mle/portfolio`, `/api/v1/mle/quote` | implemented | verified | verified | verified |
| PA-02 | Performance analytics | partial | `/analytics` | `/api/v1/tae/status`, `/api/v1/tae/performance`, `/api/v1/tae/costs`, `/api/v1/tae/attribution`, `/api/v1/tae/agents`, `POST /api/v1/tae/runs` | partial | verified | verified | verified |
| PA-03 | Position accounting | partial | `/positions` | `/api/v1/positions`, `/api/v1/mle/positions` | implemented | verified | verified | verified |
| PA-04 | Balances and ledger wallets | partial | balance tables on `/portfolio` | `/api/v1/portfolio`, `/api/v1/wallets` | partial | verified | verified | verified |
| PA-05 | Transaction ledger | absent | none | `/api/v1/transactions` | implemented | verified | verified | verified |

## Multi-Chain & Providers

| ID | Screen | Current coverage | Current route | Primary endpoints | Redesign | Desktop | Tablet | Mobile |
|---|---|---|---|---|---|---|---|---|
| MC-01 | Multi-chain analytics | partial | `/chains` | `/api/v1/chains`, `/api/v1/chains/analytics`, `/api/v1/adapters/health`, `/api/v1/ingestion/status`, `/api/v1/ingestion/checkpoints`, `/api/v1/integrity` | implemented | verified | verified | verified |
| MC-02 | Adapter and provider health | partial | adapter column on `/chains` | `/api/v1/adapters/health` | implemented | verified | verified | verified |
| MC-03 | RPC failover and venues | absent | none | `/api/v1/deployment/rpc`, `/api/v1/mle/venues` | implemented | verified | verified | verified |
| MC-04 | Integration status | partial | settings integration table | `/api/v1/system/config` | implemented | verified | verified | verified |

## Monitoring & Operations

| ID | Screen | Current coverage | Current route | Primary endpoints | Redesign | Desktop | Tablet | Mobile |
|---|---|---|---|---|---|---|---|---|
| MO-01 | System health | partial | `/monitoring` | `/api/v1/aal/health`, `/api/v1/aal/status`, `/health`, `/ready`, `/api/v1/mae/heartbeats`, `POST /api/v1/aal/runs` | implemented | verified | verified | verified |
| MO-02 | Ingestion operations | partial | checkpoints on `/chains` | `/api/v1/ingestion/status`, `/api/v1/ingestion/checkpoints`, `/api/v1/integrity` | implemented | verified | verified | verified |
| MO-03 | Deployment status | partial | settings deployment panel | `/api/v1/deployment/status`, `/api/v1/deployment/rpc` | implemented | verified | verified | verified |
| MO-04 | Dead-letter queue | absent | none | `/api/v1/deployment/dlq`, `POST /api/v1/deployment/dlq/replay` | implemented | verified | verified | verified |
| MO-05 | Reconciliation | partial | balanced/mismatched field on settings | `/api/v1/deployment/reconciliation`, `POST /api/v1/deployment/reconcile`, `/api/v1/mle/reconciliation` | implemented | verified | verified | verified |
| MO-06 | Audit log and chain verification | partial | `/audit` | `/api/v1/audit/events`, `/api/v1/audit/verify`, `/api/v1/aal/audit/verify` | implemented | verified | verified | verified |
| MO-07 | Subsystem catalog | partial | overview subsystem table | `/api/v1/system/subsystems` | implemented | verified | verified | verified |
| MO-08 | Metrics | absent | none | `/metrics` | partial | verified | verified | verified |

## Admin & Settings

| ID | Screen | Current coverage | Current route | Primary endpoints | Redesign | Desktop | Tablet | Mobile |
|---|---|---|---|---|---|---|---|---|
| AD-01 | Settings home | partial | `/settings` | `/api/v1/system/config`, `/api/v1/auth/me` | implemented | verified | verified | verified |
| AD-02 | Deployment controls | partial | readiness and status panels | `/api/v1/deployment/status`, `/api/v1/deployment/readiness`, `PUT /api/v1/deployment/controls` | partial | verified | verified | verified |
| AD-03 | Screening thresholds | partial | settings form | `/api/v1/mcie/screening`, `PUT /api/v1/mcie/screening` | partial | verified | verified | verified |
| AD-04 | Risk configuration | partial | read-only risk defaults | `/api/v1/rme/config`, `PUT /api/v1/rme/config` | implemented | verified | verified | verified |
| AD-05 | Telegram configuration status | partial | telegram tile | `/api/v1/aal/telegram`, `/api/v1/system/config` | implemented | verified | verified | verified |
| AD-06 | MFA enrollment | partial | `SecurityPanel` | `/api/v1/security/status`, `POST /api/v1/security/mfa/enroll`, `POST /api/v1/security/mfa/confirm` | implemented | verified | verified | verified |
| AD-07 | Vault and secret rotation | partial | rotate button only | `POST /api/v1/security/vault`, `POST /api/v1/security/secrets/rotate` | implemented | verified | verified | verified |

## Notifications, Search & Hidden Workflows

| ID | Screen | Current coverage | Current route | Primary endpoints | Redesign | Desktop | Tablet | Mobile |
|---|---|---|---|---|---|---|---|---|
| NS-01 | Alerts and notification center | partial | `/alerts` | `/api/v1/aal/status`, `/api/v1/aal/alerts`, `/api/v1/notifications`, `WS /api/v1/aal/ws`, `WS /api/v1/dashboard/ws`, ack, resolve | implemented | verified | verified | verified |
| NS-02 | Global Cmd-K search | absent | none | client composition over existing list/detail GETs; no new search API | implemented | verified | verified | verified |
| NS-03 | Event history | partial | events table on `/alerts` | `/api/v1/aal/events`, `WS /api/v1/aal/ws` | partial | verified | verified | verified |
| NS-04 | Scheduled reports | partial | report list on `/alerts` | `/api/v1/aal/reports` | partial | verified | verified | verified |
| NS-05 | Telegram delivery attempts | absent | none | `/api/v1/aal/telegram` | implemented | verified | verified | verified |
| HW-01 | Review modal | absent | none | read endpoints for the record under review | implemented | verified | verified | verified |
| HW-02 | Results modal | absent | none | mutation response payloads already returned by existing POST/PUT/PATCH routes | implemented | verified | verified | verified |
| HW-03 | Confirm modal | absent | none | ack, resolve, reconstruct, paper run, reconcile, MAE/TAE/AAL runs, MFA confirm | implemented | verified | verified | verified |
| HW-04 | Edit modal | absent | none | screening, strategy patch, risk config, deployment controls, wallet tags | partial | verified | verified | verified |
| HW-05 | Create modal | absent | none | wallet register/import, watchlist, HRE run, MFA enroll, vault write | implemented | verified | verified | verified |
| HW-06 | Destructive or privileged confirm | partial | confirmation phrase field only | live activation, emergency, DLQ replay, secret rotation, gated execute | implemented | verified | verified | verified |
| HW-07 | Research and validation results | partial | one-line HRE status text | `POST /api/v1/hre/runs`, `POST /api/v1/hre/paper/validation` | implemented | verified | verified | verified |
| HW-08 | Wallet onboarding flow | absent | none | HTIS register, import, watchlist member | implemented | verified | verified | verified |
| HW-09 | Drawer / inspector | absent | none | detail GETs for the selected row | implemented | verified | verified | verified |
| HW-10 | Inline re-auth challenge | partial | repeated login forms | `POST /api/v1/auth/login` | implemented | verified | verified | verified |

## Auth & System States

| ID | Screen | Current coverage | Current route | Primary endpoints | Redesign | Desktop | Tablet | Mobile |
|---|---|---|---|---|---|---|---|---|
| AS-01 | Login and session | absent | inline forms only | `POST /api/v1/auth/login`, `GET /api/v1/auth/me` | implemented | verified | verified | verified |
| AS-02 | MFA challenge | partial | MFA field on mode and security forms | MFA confirm and privileged POSTs that require `mfa_code` | implemented | verified | verified | verified |
| AS-03 | Signed-in identity and role | absent | none | `GET /api/v1/auth/me` | implemented | verified | verified | verified |
| AS-04 | Permission restricted | absent | none | 403 responses from bearer routes | implemented | verified | verified | verified |
| AS-05 | Unauthenticated | absent | audit empty state only | 401 responses | implemented | verified | verified | verified |
| AS-06 | Not found | partial | `not-found.tsx` and detail empty states | 404 from token, pair, wallet, strategy, backtest, decision, cluster | implemented | verified | verified | verified |
| AS-07 | Empty and fail-closed data | partial | `EmptyState` | successful payloads with `empty_reason` and unavailable states | implemented | verified | verified | verified |
| AS-08 | Backend unavailable and degraded | partial | `Backend unavailable` empty state; layout `API unreachable` | `/health`, `/ready`, fetch failures, WebSocket `*.error` | implemented | verified | verified | verified |

## Completion rules for later phases

A screen may move from `not_started` only when all of the following are true:

1. The screen is implemented against the endpoints listed for it, with no invented backend route.
2. Fail-closed labels from the current API are preserved.
3. Desktop, tablet, and mobile have been checked for that screen.
4. Auth, empty, error, and permission states that the screen can hit are reachable.
5. Hidden workflows used by the screen (review, create, edit, confirm, results) are registered and working.

Phases 2–24 close with every register row marked `implemented` or `partial`. Partial rows are limited by missing backend contracts or by workflows that the replacement surfaces only in part. See the [UI redesign verification report](ui-redesign-verification-report.md).
