# Endpoint-to-screen matrix

Post-redesign mapping of every current backend HTTP route and WebSocket to the screens that keep that capability. Paths and methods come from `backend/src/mtip/api/routes/*.py` as included by `backend/src/mtip/main.py`. This matrix invents no endpoints. The Current UI column records the Obsidian Signal terminal after the frontend remediation pass.

Handler count: **146** (3 health, 141 REST under `/api/v1`, 2 WebSockets).

Current UI usage:

- **wired** — a current page or component calls this route
- **helper unused** — `frontend/src/lib/api.ts` defines a helper, and no page imports it
- **unwired** — the current terminal never calls this route

Auth:

- **none** — no bearer required
- **optional** — bearer optional
- **bearer** — `require_principal`
- permission names match `backend/src/mtip/security/rbac.py`
- **owner** — additional `owner role required` check

Target screen IDs match [`screen-completion-register.md`](screen-completion-register.md). A capability may appear on more than one screen. Every row is marked preserved: the replacement UI must keep a way to reach the route. Routes the browser should not offer as an operator action are still preserved as backend capabilities and must not be dropped from the product contract.

## Health and process

| Method | Path | Auth | Current UI | Target screens | Preserved |
|---|---|---|---|---|---|
| GET | `/health` | none | wired: System Health | EO-01, MO-01, AS-08 | yes |
| GET | `/ready` | none | wired: System Health | EO-01, MO-01, AS-08 | yes |
| GET | `/metrics` | none | wired: System Health summary and raw viewer | MO-08 | yes |

## Auth

| Method | Path | Auth | Current UI | Target screens | Preserved |
|---|---|---|---|---|---|
| POST | `/api/v1/auth/login` | none | wired: `/login` and operator mutation forms | AS-01, HW-10 | yes |
| GET | `/api/v1/auth/me` | bearer | wired: login form after `POST /api/v1/auth/login` | AS-01, AS-03, AD-01 | yes |

## System and dashboard

| Method | Path | Auth | Current UI | Target screens | Preserved |
|---|---|---|---|---|---|
| GET | `/api/v1/system/status` | none | helper unused. Overview reads `/api/v1/dashboard/status` | EO-01, MO-01 | yes |
| GET | `/api/v1/system/subsystems` | none | wired: System Health | EO-01, MO-01, MO-07 | yes |
| GET | `/api/v1/system/config` | none | wired: Settings | AD-01, AD-02, MC-04 | yes |
| GET | `/api/v1/dashboard/status` | none | wired: layout and Overview | EO-01, NS-01 | yes |
| WS | `/api/v1/dashboard/ws` | none | wired: AppShell on every page | EO-01, NS-01, MO-01 | yes |

## Market, ingestion, chains

| Method | Path | Auth | Current UI | Target screens | Preserved |
|---|---|---|---|---|---|
| GET | `/api/v1/tokens` | none | wired: `/market/directory` | MI-01, MI-02, NS-02 | yes |
| GET | `/api/v1/tokens/{address}` | none | wired: `/market/tokens/[chain]/[address]` | MI-03, AS-06, HW-09 | yes |
| GET | `/api/v1/pairs` | none | wired: `/market/pairs` | MI-01, MI-04 | yes |
| GET | `/api/v1/pairs/{pair_address}` | none | wired: `/market/pairs/[pairId]` | MI-05, MI-06 | yes |
| GET | `/api/v1/pools` | none | wired: `/market/pairs` | MI-06, MI-07 | yes |
| GET | `/api/v1/launches` | none | helper unused. Launches reads `/api/v1/mcie/launches` | MI-08 | yes |
| GET | `/api/v1/ingestion/status` | none | wired: Multi-Chain and RPC | EO-01, MC-01, MO-02 | yes |
| GET | `/api/v1/ingestion/checkpoints` | none | wired: Multi-Chain and RPC | MC-01, MO-02 | yes |
| GET | `/api/v1/adapters/health` | none | wired: Multi-Chain and RPC | MC-01, MC-02 | yes |
| GET | `/api/v1/integrity` | none | wired: Multi-Chain and RPC | EO-01, MC-01, MO-02 | yes |
| GET | `/api/v1/chains` | none | helper unused. Chains page reads `/api/v1/chains/analytics` | MC-01 | yes |
| GET | `/api/v1/chains/analytics` | none | wired: layout chain selector and Multi-Chain and RPC | MC-01, EO-02 | yes |

## Ledger

| Method | Path | Auth | Current UI | Target screens | Preserved |
|---|---|---|---|---|---|
| GET | `/api/v1/wallets` | none | wired: Portfolio ledger wallets | LT-06, PA-04 | yes |
| GET | `/api/v1/positions` | none | wired: Portfolio and Cmd-K | LT-04, PA-03 | yes |
| GET | `/api/v1/orders` | none | wired: Portfolio ledger orders | LT-05 | yes |
| GET | `/api/v1/transactions` | none | wired: Portfolio transaction ledger | LT-05, PA-05 | yes |
| GET | `/api/v1/portfolio` | none | wired: Portfolio | PA-01 | yes |
| GET | `/api/v1/audit/events` | bearer, `audit:read` | wired: Audit client fetch. Server helper `fetchAuditEvents` is unused and would 401 | MO-06, AS-04, AS-05 | yes |
| GET | `/api/v1/audit/verify` | bearer, `audit:read` | unwired. Audit page calls `/api/v1/aal/audit/verify` | MO-06 | yes |
| GET | `/api/v1/notifications` | none | wired: Alerts notifications tab | NS-01 | yes |

## MCIE

| Method | Path | Auth | Current UI | Target screens | Preserved |
|---|---|---|---|---|---|
| GET | `/api/v1/mcie/status` | none | wired: Token Security Intelligence | EO-01, MI-09 | yes |
| GET | `/api/v1/mcie/scanner` | none | wired: Live Token Scanner and Cmd-K | MI-01, EO-01, AS-07 | yes |
| GET | `/api/v1/mcie/launches` | none | wired: Launches | MI-08 | yes |
| GET | `/api/v1/mcie/security` | none | wired: Security | MI-09 | yes |
| GET | `/api/v1/mcie/security/{mint}` | none | wired: token detail holder and MCIE panel | MI-03, MI-09 | yes |
| GET | `/api/v1/mcie/screening` | none | wired: Security and Settings | MI-09, AD-03 | yes |
| PUT | `/api/v1/mcie/screening` | bearer, `config:write` | wired: Settings screening form | AD-03, HW-04 | yes |
| GET | `/api/v1/mcie/signals` | none | unwired | MI-09, OI-03 | yes |

## HTIS

| Method | Path | Auth | Current UI | Target screens | Preserved |
|---|---|---|---|---|---|
| GET | `/api/v1/htis/status` | none | wired: Smart-Money Tracker | EO-01, WI-01 | yes |
| GET | `/api/v1/htis/wallets` | none | helper unused. Wallets page reads rankings and smart-money | WI-01 | yes |
| POST | `/api/v1/htis/wallets` | bearer, `config:write` | wired: Wallet Onboarding | WI-05, HW-05, HW-08 | yes |
| POST | `/api/v1/htis/wallets/import` | bearer, `config:write` | wired: `/wallets/new` and `/wallets/import` | WI-06, HW-05 | yes |
| POST | `/api/v1/htis/wallets/{address}/tags` | bearer, `config:write` | wired: wallet detail | WI-02, HW-04 | yes |
| POST | `/api/v1/htis/wallets/{address}/monitor` | bearer, `config:write` | wired: wallet detail | WI-02, HW-03 | yes |
| GET | `/api/v1/htis/wallets/{address}` | none | wired: `/wallets/[chain]/[address]` | WI-02 | yes |
| POST | `/api/v1/htis/wallets/{address}/reconstruct` | bearer, `config:write` | wired: wallet detail | WI-02, WI-07, HW-03 | yes |
| GET | `/api/v1/htis/jobs` | none | wired: Wallet Onboarding | WI-07 | yes |
| GET | `/api/v1/htis/watchlists` | none | wired: `/wallets/watchlists` | WI-08 | yes |
| POST | `/api/v1/htis/watchlists` | bearer, `config:write` | wired: Watchlists | WI-08, HW-05 | yes |
| POST | `/api/v1/htis/watchlists/{watchlist_id}/members` | bearer, `config:write` | wired: Watchlists | WI-08, HW-05 | yes |
| GET | `/api/v1/htis/rankings` | none | wired: Smart-Money Tracker and Cmd-K | WI-04 | yes |
| GET | `/api/v1/htis/smart-money` | none | wired: Smart-Money Tracker | WI-03 | yes |

## WIE

| Method | Path | Auth | Current UI | Target screens | Preserved |
|---|---|---|---|---|---|
| GET | `/api/v1/wie/status` | none | helper unused | EO-01, WI-09 | yes |
| GET | `/api/v1/wie/clusters` | none | wired: Wallet Clusters and Cmd-K | WI-01, WI-09 | yes |
| GET | `/api/v1/wie/clusters/{cluster_id}` | none | wired: `/wallets/clusters/[clusterId]` and `?cluster=` focus | WI-10 | yes |
| GET | `/api/v1/wie/graph` | none | wired: Wallet Clusters, including client filter refetch | WI-09 | yes |
| GET | `/api/v1/wie/wallets/{address}` | none | wired: `/wallets/[chain]/[address]` | WI-02 | yes |
| GET | `/api/v1/wie/wallets/{address}/funding` | none | wired: wallet detail | WI-02, WI-11 | yes |
| GET | `/api/v1/wie/wallets/{address}/reputation` | none | wired: wallet detail | WI-02 | yes |
| GET | `/api/v1/wie/token-links` | none | wired: Wallet Clusters and token detail | WI-09, MI-03 | yes |

## MSE

| Method | Path | Auth | Current UI | Target screens | Preserved |
|---|---|---|---|---|---|
| GET | `/api/v1/mse/status` | none | helper unused. Opportunity board reads opportunities and regime | EO-01, OI-01 | yes |
| GET | `/api/v1/mse/strategies` | none | wired: Strategies | SR-01, OI-01 | yes |
| GET | `/api/v1/mse/strategies/{strategy_id}` | none | wired: `/strategies/[strategyId]` | SR-02 | yes |
| PATCH | `/api/v1/mse/strategies/{strategy_id}` | bearer, `config:write` | wired: Strategies enable/pause | SR-02, HW-04 | yes |
| GET | `/api/v1/mse/signals` | none | wired: Strategies | SR-01, OI-03 | yes |
| GET | `/api/v1/mse/regime` | none | wired: Opportunity Board | OI-01, SR-01 | yes |
| GET | `/api/v1/mse/opportunities` | none | wired: Overview, Opportunity Board, Cmd-K | OI-01 | yes |
| GET | `/api/v1/mse/comparison` | none | wired: Strategies | SR-01, OI-01 | yes |
| GET | `/api/v1/mse/opportunities/{token_id}/history` | none | wired: opportunity detail | OI-02 | yes |

## MAE

| Method | Path | Auth | Current UI | Target screens | Preserved |
|---|---|---|---|---|---|
| GET | `/api/v1/agents/status` | none | helper unused. Command center reads `/api/v1/mae/status` | AC-01 | yes |
| GET | `/api/v1/mae/status` | none | wired: Overview, Agents, agent detail, Cmd-K | AC-01, AC-02, AC-03, AC-04, AC-05, AC-06, AC-07, EO-01, LT-01 | yes |
| GET | `/api/v1/mae/heartbeats` | none | wired: Agents and System Health | AC-01, MO-01 | yes |
| GET | `/api/v1/mae/executions` | none | wired: Agents | AC-01, AC-09 | yes |
| GET | `/api/v1/mae/decisions` | none | wired: Agents | AC-01, AC-08 | yes |
| GET | `/api/v1/mae/decisions/{decision_id}` | none | wired: `/agents/decisions/[decisionId]` | AC-08 | yes |
| GET | `/api/v1/mae/proposals` | none | wired: Live Execution proposal context | LT-01, AC-01 | yes |
| GET | `/api/v1/mae/costs` | none | helper unused | AC-01, AC-02, AC-03, AC-04, AC-05, AC-06, AC-07 | yes |
| POST | `/api/v1/mae/runs` | bearer, `agent:invoke` or `config:write` | wired: Six-Agent Command Center | AC-01, HW-03 | yes |

## RME

| Method | Path | Auth | Current UI | Target screens | Preserved |
|---|---|---|---|---|---|
| GET | `/api/v1/rme/status` | none | wired: Risk Console | RG-01, EO-01, LT-01 | yes |
| GET | `/api/v1/rme/config` | none | wired: Risk Console and Paper Trading | RG-02, AD-04 | yes |
| PUT | `/api/v1/rme/config` | bearer, `config:write`, owner, MFA if enrolled | wired: Risk Console | RG-02, AD-04, HW-04 | yes |
| GET | `/api/v1/rme/exposure` | none | wired: Risk Console breakdown and allocation chart | RG-01, RG-03 | yes |
| GET | `/api/v1/rme/assessments` | none | wired: Risk | RG-04 | yes |
| GET | `/api/v1/rme/stops` | none | wired: Risk | RG-05 | yes |
| GET | `/api/v1/rme/trailing` | none | wired: Risk | RG-05 | yes |
| GET | `/api/v1/rme/mode` | none | unwired. Pages read mode from `/rme/status` | RG-01, LT-01 | yes |
| POST | `/api/v1/rme/mode/live` | bearer, `risk:override`, owner | unwired. UI activates live through `/deployment/activate-live` | LT-02, HW-06 | yes |
| POST | `/api/v1/rme/mode/paper` | bearer, `risk:override`, owner | wired: Risk Console | RG-01, LT-01, HW-06 | yes |
| POST | `/api/v1/rme/emergency` | bearer, `risk:override`, owner | wired: header and Risk Console confirmation modal | EO-03, RG-06, HW-06 | yes |
| POST | `/api/v1/rme/emergency/reset` | bearer, `risk:override`, owner | wired: Risk Console | RG-06, HW-06 | yes |
| GET | `/api/v1/rme/signer` | none | wired: Risk | RG-07, LT-03 | yes |
| POST | `/api/v1/rme/sign` | bearer, `signing:sign`; agents 403 | unwired. Operator UI must not become a general signing console; the capability stays on the signer boundary | LT-03, AS-04 | yes |
| GET | `/api/v1/rme/authorizations` | bearer, `trading:read` | wired: Risk Console after sign-in | RG-04, LT-03 | yes |

## HRE

| Method | Path | Auth | Current UI | Target screens | Preserved |
|---|---|---|---|---|---|
| GET | `/api/v1/hre/status` | none | wired: Overview, Backtesting | SR-03, EO-01 | yes |
| GET | `/api/v1/hre/coverage` | none | wired: Backtesting Lab | SR-03 | yes |
| GET | `/api/v1/hre/replays` | none | wired: Backtesting | SR-03, SR-05 | yes |
| GET | `/api/v1/hre/backtests` | none | wired: Backtesting | SR-03 | yes |
| GET | `/api/v1/hre/backtests/{backtest_id}` | none | wired: `/backtesting/[backtestId]` | SR-04 | yes |
| POST | `/api/v1/hre/runs` | bearer, `config:write` | wired: BacktestControls | SR-03, HW-05, HW-07, HW-02 | yes |
| GET | `/api/v1/hre/paper` | none | wired: Overview and Paper Trading | PT-01 | yes |
| GET | `/api/v1/hre/shadow` | none | wired: Paper Trading | PT-02 | yes |
| POST | `/api/v1/hre/paper/runs` | bearer, `trading:execute` | wired: Paper Trading | PT-01, HW-03 | yes |
| POST | `/api/v1/hre/paper/validation` | bearer, `trading:execute` | wired: Paper Trading | PT-03, HW-07 | yes |

## MLE

| Method | Path | Auth | Current UI | Target screens | Preserved |
|---|---|---|---|---|---|
| GET | `/api/v1/mle/status` | none | wired: Live Execution | LT-01, EO-01, PA-01 | yes |
| GET | `/api/v1/mle/readiness` | none | wired: Live Execution | LT-02, LT-03 | yes |
| GET | `/api/v1/mle/venues` | none | wired: Live Execution and Multi-Chain | LT-03, MC-03 | yes |
| GET | `/api/v1/mle/quote` | none | wired: Live Execution | LT-03, PA-01 | yes |
| GET | `/api/v1/mle/orders` | none | wired: Live Execution | LT-05 | yes |
| GET | `/api/v1/mle/positions` | none | wired: Live Execution | LT-04, PT-01 | yes |
| GET | `/api/v1/mle/receipts` | none | wired: Live Execution | LT-05 | yes |
| GET | `/api/v1/mle/attempts` | none | wired: Live Execution attempts table | LT-03, LT-05 | yes |
| GET | `/api/v1/mle/reconciliation` | none | wired: Live Execution | LT-07, MO-05 | yes |
| GET | `/api/v1/mle/portfolio` | none | unwired | PA-01, LT-04 | yes |
| POST | `/api/v1/mle/execute` | bearer, `trading:execute`, owner; agents 403 | wired: gated Broadcast handler, disabled while readiness `ready` is false | LT-03, HW-06 | yes |

## TAE

| Method | Path | Auth | Current UI | Target screens | Preserved |
|---|---|---|---|---|---|
| GET | `/api/v1/tae/status` | none | wired: Portfolio | PA-01, PA-02, EO-01 | yes |
| GET | `/api/v1/tae/portfolio` | none | helper unused | PA-01 | yes |
| GET | `/api/v1/tae/performance` | none | wired: Portfolio books and PnL charts | PA-02 | yes |
| GET | `/api/v1/tae/costs` | none | wired: Portfolio book costs | PA-02, LT-05 | yes |
| GET | `/api/v1/tae/attribution` | none | helper unused | PA-02, SR-01 | yes |
| GET | `/api/v1/tae/agents` | none | helper unused | PA-02, AC-01 | yes |
| POST | `/api/v1/tae/runs` | bearer, `config:write` | wired: Portfolio TAE cycle | PA-02, HW-03 | yes |

## AAL

| Method | Path | Auth | Current UI | Target screens | Preserved |
|---|---|---|---|---|---|
| GET | `/api/v1/aal/status` | none | wired: Overview, Alerts, Monitoring | NS-01, MO-01, EO-01 | yes |
| GET | `/api/v1/aal/alerts` | none | unwired. Alerts page uses the status snapshot | NS-01 | yes |
| GET | `/api/v1/aal/events` | none | wired: Alerts events tab | NS-03 | yes |
| GET | `/api/v1/aal/health` | none | wired: System Health | MO-01 | yes |
| GET | `/api/v1/aal/reports` | none | wired: Alerts reports tab | NS-04 | yes |
| GET | `/api/v1/aal/telegram` | none | wired: Alerts and Settings | NS-05, AD-05 | yes |
| GET | `/api/v1/aal/audit/verify` | bearer, `audit:read` | wired: Audit | MO-06 | yes |
| POST | `/api/v1/aal/alerts/{alert_id}/ack` | bearer, `trading:read` | wired: Alerts | NS-01, HW-01, HW-03 | yes |
| POST | `/api/v1/aal/alerts/{alert_id}/resolve` | bearer, `config:write` | wired: Alerts | NS-01, HW-03 | yes |
| POST | `/api/v1/aal/runs` | bearer, `config:write` | wired: System Health | MO-01, HW-03 | yes |
| WS | `/api/v1/aal/ws` | none | wired: Alerts | NS-01, NS-03 | yes |

## Deployment

| Method | Path | Auth | Current UI | Target screens | Preserved |
|---|---|---|---|---|---|
| GET | `/api/v1/deployment/readiness` | optional bearer | wired: Overview, Risk, Execution, Settings, live ceremony | LT-02, RG-01, AD-02 | yes |
| GET | `/api/v1/deployment/status` | none | wired: Settings | AD-02, MO-03 | yes |
| POST | `/api/v1/deployment/activate-live` | bearer, `risk:override`, owner, MFA, confirmation `ACTIVATE LIVE TRADING` | wired: live activation ceremony | LT-02, HW-06 | yes |
| PUT | `/api/v1/deployment/controls` | bearer, `config:write`, owner, MFA if enrolled | wired: Settings controls form | AD-02, HW-04 | yes |
| GET | `/api/v1/deployment/dlq` | bearer, `system:read` | wired: System Health | MO-04, AS-04 | yes |
| POST | `/api/v1/deployment/dlq/replay` | bearer, `config:write`, owner, MFA if enrolled | wired: System Health | MO-04, HW-06 | yes |
| GET | `/api/v1/deployment/rpc` | none | wired: Multi-Chain and RPC | MC-03, MO-03 | yes |
| POST | `/api/v1/deployment/reconcile` | bearer, `trading:read` | wired: System Health | MO-05, HW-03 | yes |
| GET | `/api/v1/deployment/reconciliation` | none | wired: System Health | MO-05 | yes |

## Security

| Method | Path | Auth | Current UI | Target screens | Preserved |
|---|---|---|---|---|---|
| GET | `/api/v1/security/status` | bearer, `system:read` | wired: Settings | AD-06, AS-04 | yes |
| POST | `/api/v1/security/mfa/enroll` | bearer, `config:write`, owner | wired: Settings | AD-06, AS-02, HW-05 | yes |
| POST | `/api/v1/security/mfa/confirm` | bearer, `config:write`, owner | wired: Settings | AD-06, AS-02, HW-03 | yes |
| POST | `/api/v1/security/vault` | bearer, `config:write`, owner, MFA | wired: Settings vault tab | AD-07, HW-05 | yes |
| POST | `/api/v1/security/secrets/rotate` | bearer, `config:write`, owner, MFA | wired: Settings | AD-07, HW-06 | yes |

## Coverage checks

| Check | Result |
|---|---|
| Every decorator in `backend/src/mtip/api/routes` appears above | 146 / 146 |
| Invented paths | none |
| WebSockets mapped | `/api/v1/dashboard/ws`, `/api/v1/aal/ws` |
| Unwired routes assigned a target screen | yes |
| Live, paper, shadow, and simulated labels | unchanged; screens must keep the existing result labels |

## Current wiring summary

Wired reads and writes are the subset the redesigned terminal now calls. Remaining helper-unused or unwired rows are capabilities the UI does not currently invoke: `/api/v1/system/status`, `/api/v1/chains`, `/api/v1/launches`, `/api/v1/htis/wallets`, `/api/v1/wie/status`, `/api/v1/mse/status`, `/api/v1/agents/status`, `/api/v1/mae/costs`, `/api/v1/mcie/signals`, `/api/v1/rme/mode`, `/api/v1/rme/mode/live`, `/api/v1/rme/sign`, `/api/v1/aal/alerts`, `/api/v1/tae/portfolio`, `/api/v1/tae/attribution`, `/api/v1/tae/agents`, `/api/v1/mle/portfolio`, and `/api/v1/audit/verify`. Equivalent screens read sibling routes or keep signing on the isolated signer boundary.

`POST /api/v1/rme/sign` and `POST /api/v1/mle/execute` stay owner/signer gated. Agents remain unable to sign or broadcast. The redesigned UI must show those gates. It must not add a bypass.
