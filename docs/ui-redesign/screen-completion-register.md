# Screen completion register

Master tracking register for the MTIP UI/UX redesign. Phase 1 initializes every target screen. No redesign screen is implemented in this phase.

Status vocabulary:

| Field | Values |
|---|---|
| Redesign status | `not_started` for every row in this baseline |
| Current coverage | `present` usable current page; `partial` current page or fragment exists but the workflow is incomplete; `absent` no current UI |
| Breakpoints | Desktop, tablet, and mobile are all `not_started` until the replacement is built and checked |

Current coverage describes the existing terminal only. It is not redesign completion.

Honesty constraints that every later screen must keep: paper is the default; live signing and broadcast are blocked; Grok may be unset; paper/shadow/simulated results are never live profit; missing values stay unavailable, unverified, unconfigured, or insufficient_sample; Sui, Aptos, TON, and Tron stay reachability-only.

## Register summary

| Group | Screens | Redesign status | Current coverage |
|---|---|---|---|
| Executive Overview | 3 | not_started | partial |
| Market Intelligence | 9 | not_started | partial |
| Wallet Intelligence & Clusters | 11 | not_started | partial |
| Opportunity Intelligence | 3 | not_started | partial |
| Six-Agent Command Center | 9 | not_started | partial |
| Risk Governance | 7 | not_started | partial |
| Strategy Research & Backtesting | 5 | not_started | partial |
| Paper Trading | 3 | not_started | partial |
| Live Trading & Execution | 7 | not_started | partial |
| Portfolio & Accounting | 5 | not_started | partial |
| Multi-Chain & Providers | 4 | not_started | partial |
| Monitoring & Operations | 8 | not_started | partial |
| Admin & Settings | 7 | not_started | partial |
| Notifications, Search & Hidden Workflows | 15 | not_started | mostly absent |
| Auth & System States | 8 | not_started | mostly absent |
| **Total** | **104** | **not_started** | |

## Executive Overview

| ID | Screen | Current coverage | Current route | Primary endpoints | Redesign | Desktop | Tablet | Mobile |
|---|---|---|---|---|---|---|---|---|
| EO-01 | Executive overview | partial | `/` | `/health`, `/ready`, `/api/v1/system/status`, `/api/v1/system/subsystems`, `/api/v1/dashboard/status`, `WS /api/v1/dashboard/ws`, subsystem status GETs | not_started | not_started | not_started | not_started |
| EO-02 | Cross-book snapshot | partial | `/` and `/portfolio` tiles | `/api/v1/tae/status`, `/api/v1/portfolio`, `/api/v1/chains/analytics` | not_started | not_started | not_started | not_started |
| EO-03 | Operator action strip | partial | `RiskControls` on `/` | `/api/v1/rme/emergency`, `/api/v1/rme/mode/paper`, `/api/v1/deployment/activate-live` | not_started | not_started | not_started | not_started |

## Market Intelligence

| ID | Screen | Current coverage | Current route | Primary endpoints | Redesign | Desktop | Tablet | Mobile |
|---|---|---|---|---|---|---|---|---|
| MI-01 | Live token scanner | partial | `/scanner` | `/api/v1/mcie/scanner`, `/api/v1/pairs`, `/api/v1/tokens` | not_started | not_started | not_started | not_started |
| MI-02 | Token directory | absent | none | `/api/v1/tokens` | not_started | not_started | not_started | not_started |
| MI-03 | Token detail | partial | `/tokens/[address]` | `/api/v1/tokens/{address}`, `/api/v1/mcie/security/{mint}`, `/api/v1/wie/token-links` | not_started | not_started | not_started | not_started |
| MI-04 | Pair directory | partial | pair table on `/scanner` | `/api/v1/pairs` | not_started | not_started | not_started | not_started |
| MI-05 | Pair detail | partial | `/pairs/[address]` | `/api/v1/pairs/{pair_address}` | not_started | not_started | not_started | not_started |
| MI-06 | Pool directory | absent | none | `/api/v1/pools` | not_started | not_started | not_started | not_started |
| MI-07 | Pool detail | partial | pool block on pair detail | `/api/v1/pools`, `/api/v1/pairs/{pair_address}` | not_started | not_started | not_started | not_started |
| MI-08 | New token launches | partial | `/launches` | `/api/v1/mcie/launches`, `/api/v1/launches` | not_started | not_started | not_started | not_started |
| MI-09 | Token security intelligence | partial | `/security` | `/api/v1/mcie/security`, `/api/v1/mcie/security/{mint}`, `/api/v1/mcie/screening`, `/api/v1/mcie/signals`, `/api/v1/mcie/status` | not_started | not_started | not_started | not_started |

## Wallet Intelligence & Clusters

| ID | Screen | Current coverage | Current route | Primary endpoints | Redesign | Desktop | Tablet | Mobile |
|---|---|---|---|---|---|---|---|---|
| WI-01 | Wallet intelligence home | partial | `/wallets` | `/api/v1/htis/wallets`, `/api/v1/htis/status`, `/api/v1/wie/clusters` | not_started | not_started | not_started | not_started |
| WI-02 | Wallet detail | partial | `/wallets/[address]` | `/api/v1/htis/wallets/{address}`, `/api/v1/wie/wallets/{address}`, funding, reputation, tags, monitor, reconstruct | not_started | not_started | not_started | not_started |
| WI-03 | Smart-money tracker | partial | `/smart-money` | `/api/v1/htis/smart-money` | not_started | not_started | not_started | not_started |
| WI-04 | Trader rankings | partial | `/traders` | `/api/v1/htis/rankings` | not_started | not_started | not_started | not_started |
| WI-05 | Wallet onboarding | absent | none | `POST /api/v1/htis/wallets` | not_started | not_started | not_started | not_started |
| WI-06 | Wallet import | absent | none | `POST /api/v1/htis/wallets/import` | not_started | not_started | not_started | not_started |
| WI-07 | Reconstruction jobs | absent | none | `/api/v1/htis/jobs`, `POST /api/v1/htis/wallets/{address}/reconstruct` | not_started | not_started | not_started | not_started |
| WI-08 | Watchlists | absent | none | `/api/v1/htis/watchlists`, create, add member | not_started | not_started | not_started | not_started |
| WI-09 | Relationship graph | partial | `/graph` | `/api/v1/wie/graph`, `/api/v1/wie/clusters`, `/api/v1/wie/status`, `/api/v1/wie/token-links` | not_started | not_started | not_started | not_started |
| WI-10 | Cluster detail | absent | none | `/api/v1/wie/clusters/{cluster_id}` | not_started | not_started | not_started | not_started |
| WI-11 | Funding relationships | absent | none | `/api/v1/wie/wallets/{address}/funding` | not_started | not_started | not_started | not_started |

## Opportunity Intelligence

| ID | Screen | Current coverage | Current route | Primary endpoints | Redesign | Desktop | Tablet | Mobile |
|---|---|---|---|---|---|---|---|---|
| OI-01 | Opportunity board | partial | opportunity table on `/strategies` | `/api/v1/mse/opportunities`, `/api/v1/mse/regime`, `/api/v1/mse/status`, `/api/v1/mse/comparison` | not_started | not_started | not_started | not_started |
| OI-02 | Opportunity detail and score history | absent | none | `/api/v1/mse/opportunities/{token_id}/history` | not_started | not_started | not_started | not_started |
| OI-03 | Signal tape | partial | signals table on `/strategies` | `/api/v1/mse/signals`, `/api/v1/mcie/signals` | not_started | not_started | not_started | not_started |

## Six-Agent Command Center

| ID | Screen | Current coverage | Current route | Primary endpoints | Redesign | Desktop | Tablet | Mobile |
|---|---|---|---|---|---|---|---|---|
| AC-01 | Agent command center | partial | `/agents` | `/api/v1/mae/status`, `/api/v1/agents/status`, `/api/v1/mae/heartbeats`, `/api/v1/mae/costs`, `/api/v1/mae/decisions`, `/api/v1/mae/executions`, `/api/v1/mae/proposals`, `POST /api/v1/mae/runs` | not_started | not_started | not_started | not_started |
| AC-02 | Scout detail | absent | agent card only | MAE status, heartbeats, costs, decisions filtered to scout | not_started | not_started | not_started | not_started |
| AC-03 | Filter detail | absent | agent card only | same, filter | not_started | not_started | not_started | not_started |
| AC-04 | Analyst detail | absent | agent card only | same, analyst | not_started | not_started | not_started | not_started |
| AC-05 | Risk agent detail | absent | agent card only | same, risk | not_started | not_started | not_started | not_started |
| AC-06 | Executor detail | absent | agent card only | same, executor | not_started | not_started | not_started | not_started |
| AC-07 | Logger detail | absent | agent card only | same, logger | not_started | not_started | not_started | not_started |
| AC-08 | Decision detail | absent | none | `/api/v1/mae/decisions/{decision_id}` | not_started | not_started | not_started | not_started |
| AC-09 | Agent execution log | partial | executions table on `/agents` | `/api/v1/mae/executions` | not_started | not_started | not_started | not_started |

## Risk Governance

| ID | Screen | Current coverage | Current route | Primary endpoints | Redesign | Desktop | Tablet | Mobile |
|---|---|---|---|---|---|---|---|---|
| RG-01 | Risk overview | partial | `/risk` | `/api/v1/rme/status`, `/api/v1/rme/mode`, `/api/v1/rme/exposure`, `/api/v1/deployment/readiness` | not_started | not_started | not_started | not_started |
| RG-02 | Risk limits editor | partial | limits JSON on `/risk` and `/settings` | `/api/v1/rme/config`, `PUT /api/v1/rme/config` | not_started | not_started | not_started | not_started |
| RG-03 | Exposure | partial | exposure tile | `/api/v1/rme/exposure`, `/api/v1/rme/status` | not_started | not_started | not_started | not_started |
| RG-04 | Risk assessments and authorizations | partial | assessments table | `/api/v1/rme/assessments`, `/api/v1/rme/authorizations` | not_started | not_started | not_started | not_started |
| RG-05 | Stops and trailing stops | partial | event tables on `/risk` | `/api/v1/rme/stops`, `/api/v1/rme/trailing` | not_started | not_started | not_started | not_started |
| RG-06 | Emergency suspension | partial | `RiskControls` | `POST /api/v1/rme/emergency`, `POST /api/v1/rme/emergency/reset` | not_started | not_started | not_started | not_started |
| RG-07 | Signer readiness | partial | signer tile on `/risk` | `/api/v1/rme/signer` | not_started | not_started | not_started | not_started |

## Strategy Research & Backtesting

| ID | Screen | Current coverage | Current route | Primary endpoints | Redesign | Desktop | Tablet | Mobile |
|---|---|---|---|---|---|---|---|---|
| SR-01 | Strategy management | partial | `/strategies` | `/api/v1/mse/strategies`, comparison, regime, signals, `/api/v1/tae/attribution` | not_started | not_started | not_started | not_started |
| SR-02 | Strategy detail and edit | absent | rule JSON only | `/api/v1/mse/strategies/{strategy_id}`, `PATCH /api/v1/mse/strategies/{strategy_id}` | not_started | not_started | not_started | not_started |
| SR-03 | Backtesting workspace | partial | `/backtesting` | `/api/v1/hre/status`, `/api/v1/hre/coverage`, `/api/v1/hre/backtests`, `/api/v1/hre/replays`, `POST /api/v1/hre/runs` | not_started | not_started | not_started | not_started |
| SR-04 | Backtest detail | absent | none | `/api/v1/hre/backtests/{backtest_id}` | not_started | not_started | not_started | not_started |
| SR-05 | Replay detail | partial | replay table | `/api/v1/hre/replays` | not_started | not_started | not_started | not_started |

## Paper Trading

| ID | Screen | Current coverage | Current route | Primary endpoints | Redesign | Desktop | Tablet | Mobile |
|---|---|---|---|---|---|---|---|---|
| PT-01 | Paper book | partial | `/paper` | `/api/v1/hre/paper`, `/api/v1/mle/positions`, `POST /api/v1/hre/paper/runs` | not_started | not_started | not_started | not_started |
| PT-02 | Shadow book | partial | shadow tables on `/paper` | `/api/v1/hre/shadow` | not_started | not_started | not_started | not_started |
| PT-03 | Paper validation | absent | none | `POST /api/v1/hre/paper/validation` | not_started | not_started | not_started | not_started |

## Live Trading & Execution

| ID | Screen | Current coverage | Current route | Primary endpoints | Redesign | Desktop | Tablet | Mobile |
|---|---|---|---|---|---|---|---|---|
| LT-01 | Autonomous trading desk | partial | `/trading` | `/api/v1/mae/status`, `/api/v1/mae/proposals`, `/api/v1/rme/status`, `/api/v1/mle/status` | not_started | not_started | not_started | not_started |
| LT-02 | Live readiness and activation | partial | `LiveReadinessGate` and `RiskControls` | `/api/v1/deployment/readiness`, `/api/v1/mle/readiness`, `POST /api/v1/deployment/activate-live`, `POST /api/v1/rme/mode/live` | not_started | not_started | not_started | not_started |
| LT-03 | Execution console | partial | quote preview on `/portfolio`; broadcast flag | `/api/v1/mle/quote`, `/api/v1/mle/venues`, `/api/v1/mle/attempts`, `/api/v1/mle/readiness`, `/api/v1/rme/signer`, `/api/v1/rme/authorizations`, `POST /api/v1/mle/execute`, `POST /api/v1/rme/sign` | not_started | not_started | not_started | not_started |
| LT-04 | Open positions | partial | `/positions` | `/api/v1/mle/positions`, `/api/v1/positions`, `/api/v1/mle/portfolio` | not_started | not_started | not_started | not_started |
| LT-05 | Trade history | partial | `/history` | `/api/v1/mle/orders`, `/api/v1/mle/receipts`, `/api/v1/mle/attempts`, `/api/v1/orders`, `/api/v1/transactions`, `/api/v1/tae/costs` | not_started | not_started | not_started | not_started |
| LT-06 | Trading wallets | absent | none | `/api/v1/wallets` | not_started | not_started | not_started | not_started |
| LT-07 | Execution reconciliation | absent | none | `/api/v1/mle/reconciliation` | not_started | not_started | not_started | not_started |

## Portfolio & Accounting

| ID | Screen | Current coverage | Current route | Primary endpoints | Redesign | Desktop | Tablet | Mobile |
|---|---|---|---|---|---|---|---|---|
| PA-01 | Portfolio books | partial | `/portfolio` | `/api/v1/portfolio`, `/api/v1/tae/status`, `/api/v1/tae/portfolio`, `/api/v1/mle/portfolio`, `/api/v1/mle/quote` | not_started | not_started | not_started | not_started |
| PA-02 | Performance analytics | partial | `/analytics` | `/api/v1/tae/status`, `/api/v1/tae/performance`, `/api/v1/tae/costs`, `/api/v1/tae/attribution`, `/api/v1/tae/agents`, `POST /api/v1/tae/runs` | not_started | not_started | not_started | not_started |
| PA-03 | Position accounting | partial | `/positions` | `/api/v1/positions`, `/api/v1/mle/positions` | not_started | not_started | not_started | not_started |
| PA-04 | Balances and ledger wallets | partial | balance tables on `/portfolio` | `/api/v1/portfolio`, `/api/v1/wallets` | not_started | not_started | not_started | not_started |
| PA-05 | Transaction ledger | absent | none | `/api/v1/transactions` | not_started | not_started | not_started | not_started |

## Multi-Chain & Providers

| ID | Screen | Current coverage | Current route | Primary endpoints | Redesign | Desktop | Tablet | Mobile |
|---|---|---|---|---|---|---|---|---|
| MC-01 | Multi-chain analytics | partial | `/chains` | `/api/v1/chains`, `/api/v1/chains/analytics`, `/api/v1/adapters/health`, `/api/v1/ingestion/status`, `/api/v1/ingestion/checkpoints`, `/api/v1/integrity` | not_started | not_started | not_started | not_started |
| MC-02 | Adapter and provider health | partial | adapter column on `/chains` | `/api/v1/adapters/health` | not_started | not_started | not_started | not_started |
| MC-03 | RPC failover and venues | absent | none | `/api/v1/deployment/rpc`, `/api/v1/mle/venues` | not_started | not_started | not_started | not_started |
| MC-04 | Integration status | partial | settings integration table | `/api/v1/system/config` | not_started | not_started | not_started | not_started |

## Monitoring & Operations

| ID | Screen | Current coverage | Current route | Primary endpoints | Redesign | Desktop | Tablet | Mobile |
|---|---|---|---|---|---|---|---|---|
| MO-01 | System health | partial | `/monitoring` | `/api/v1/aal/health`, `/api/v1/aal/status`, `/health`, `/ready`, `/api/v1/mae/heartbeats`, `POST /api/v1/aal/runs` | not_started | not_started | not_started | not_started |
| MO-02 | Ingestion operations | partial | checkpoints on `/chains` | `/api/v1/ingestion/status`, `/api/v1/ingestion/checkpoints`, `/api/v1/integrity` | not_started | not_started | not_started | not_started |
| MO-03 | Deployment status | partial | settings deployment panel | `/api/v1/deployment/status`, `/api/v1/deployment/rpc` | not_started | not_started | not_started | not_started |
| MO-04 | Dead-letter queue | absent | none | `/api/v1/deployment/dlq`, `POST /api/v1/deployment/dlq/replay` | not_started | not_started | not_started | not_started |
| MO-05 | Reconciliation | partial | balanced/mismatched field on settings | `/api/v1/deployment/reconciliation`, `POST /api/v1/deployment/reconcile`, `/api/v1/mle/reconciliation` | not_started | not_started | not_started | not_started |
| MO-06 | Audit log and chain verification | partial | `/audit` | `/api/v1/audit/events`, `/api/v1/audit/verify`, `/api/v1/aal/audit/verify` | not_started | not_started | not_started | not_started |
| MO-07 | Subsystem catalog | partial | overview subsystem table | `/api/v1/system/subsystems` | not_started | not_started | not_started | not_started |
| MO-08 | Metrics | absent | none | `/metrics` | not_started | not_started | not_started | not_started |

## Admin & Settings

| ID | Screen | Current coverage | Current route | Primary endpoints | Redesign | Desktop | Tablet | Mobile |
|---|---|---|---|---|---|---|---|---|
| AD-01 | Settings home | partial | `/settings` | `/api/v1/system/config`, `/api/v1/auth/me` | not_started | not_started | not_started | not_started |
| AD-02 | Deployment controls | partial | readiness and status panels | `/api/v1/deployment/status`, `/api/v1/deployment/readiness`, `PUT /api/v1/deployment/controls` | not_started | not_started | not_started | not_started |
| AD-03 | Screening thresholds | partial | settings form | `/api/v1/mcie/screening`, `PUT /api/v1/mcie/screening` | not_started | not_started | not_started | not_started |
| AD-04 | Risk configuration | partial | read-only risk defaults | `/api/v1/rme/config`, `PUT /api/v1/rme/config` | not_started | not_started | not_started | not_started |
| AD-05 | Telegram configuration status | partial | telegram tile | `/api/v1/aal/telegram`, `/api/v1/system/config` | not_started | not_started | not_started | not_started |
| AD-06 | MFA enrollment | partial | `SecurityPanel` | `/api/v1/security/status`, `POST /api/v1/security/mfa/enroll`, `POST /api/v1/security/mfa/confirm` | not_started | not_started | not_started | not_started |
| AD-07 | Vault and secret rotation | partial | rotate button only | `POST /api/v1/security/vault`, `POST /api/v1/security/secrets/rotate` | not_started | not_started | not_started | not_started |

## Notifications, Search & Hidden Workflows

| ID | Screen | Current coverage | Current route | Primary endpoints | Redesign | Desktop | Tablet | Mobile |
|---|---|---|---|---|---|---|---|---|
| NS-01 | Alerts and notification center | partial | `/alerts` | `/api/v1/aal/status`, `/api/v1/aal/alerts`, `/api/v1/notifications`, `WS /api/v1/aal/ws`, `WS /api/v1/dashboard/ws`, ack, resolve | not_started | not_started | not_started | not_started |
| NS-02 | Global Cmd-K search | absent | none | client composition over existing list/detail GETs; no new search API | not_started | not_started | not_started | not_started |
| NS-03 | Event history | partial | events table on `/alerts` | `/api/v1/aal/events`, `WS /api/v1/aal/ws` | not_started | not_started | not_started | not_started |
| NS-04 | Scheduled reports | partial | report list on `/alerts` | `/api/v1/aal/reports` | not_started | not_started | not_started | not_started |
| NS-05 | Telegram delivery attempts | absent | none | `/api/v1/aal/telegram` | not_started | not_started | not_started | not_started |
| HW-01 | Review modal | absent | none | read endpoints for the record under review | not_started | not_started | not_started | not_started |
| HW-02 | Results modal | absent | none | mutation response payloads already returned by existing POST/PUT/PATCH routes | not_started | not_started | not_started | not_started |
| HW-03 | Confirm modal | absent | none | ack, resolve, reconstruct, paper run, reconcile, MAE/TAE/AAL runs, MFA confirm | not_started | not_started | not_started | not_started |
| HW-04 | Edit modal | absent | none | screening, strategy patch, risk config, deployment controls, wallet tags | not_started | not_started | not_started | not_started |
| HW-05 | Create modal | absent | none | wallet register/import, watchlist, HRE run, MFA enroll, vault write | not_started | not_started | not_started | not_started |
| HW-06 | Destructive or privileged confirm | partial | confirmation phrase field only | live activation, emergency, DLQ replay, secret rotation, gated execute | not_started | not_started | not_started | not_started |
| HW-07 | Research and validation results | partial | one-line HRE status text | `POST /api/v1/hre/runs`, `POST /api/v1/hre/paper/validation` | not_started | not_started | not_started | not_started |
| HW-08 | Wallet onboarding flow | absent | none | HTIS register, import, watchlist member | not_started | not_started | not_started | not_started |
| HW-09 | Drawer / inspector | absent | none | detail GETs for the selected row | not_started | not_started | not_started | not_started |
| HW-10 | Inline re-auth challenge | partial | repeated login forms | `POST /api/v1/auth/login` | not_started | not_started | not_started | not_started |

## Auth & System States

| ID | Screen | Current coverage | Current route | Primary endpoints | Redesign | Desktop | Tablet | Mobile |
|---|---|---|---|---|---|---|---|---|
| AS-01 | Login and session | absent | inline forms only | `POST /api/v1/auth/login`, `GET /api/v1/auth/me` | not_started | not_started | not_started | not_started |
| AS-02 | MFA challenge | partial | MFA field on mode and security forms | MFA confirm and privileged POSTs that require `mfa_code` | not_started | not_started | not_started | not_started |
| AS-03 | Signed-in identity and role | absent | none | `GET /api/v1/auth/me` | not_started | not_started | not_started | not_started |
| AS-04 | Permission restricted | absent | none | 403 responses from bearer routes | not_started | not_started | not_started | not_started |
| AS-05 | Unauthenticated | absent | audit empty state only | 401 responses | not_started | not_started | not_started | not_started |
| AS-06 | Not found | partial | `not-found.tsx` and detail empty states | 404 from token, pair, wallet, strategy, backtest, decision, cluster | not_started | not_started | not_started | not_started |
| AS-07 | Empty and fail-closed data | partial | `EmptyState` | successful payloads with `empty_reason` and unavailable states | not_started | not_started | not_started | not_started |
| AS-08 | Backend unavailable and degraded | partial | `Backend unavailable` empty state; layout `API unreachable` | `/health`, `/ready`, fetch failures, WebSocket `*.error` | not_started | not_started | not_started | not_started |

## Completion rules for later phases

A screen may move from `not_started` only when all of the following are true:

1. The screen is implemented against the endpoints listed for it, with no invented backend route.
2. Fail-closed labels from the current API are preserved.
3. Desktop, tablet, and mobile have been checked for that screen.
4. Auth, empty, error, and permission states that the screen can hit are reachable.
5. Hidden workflows used by the screen (review, create, edit, confirm, results) are registered and working.

Phase 1 closes with every redesign status still `not_started`.
