# Endpoint-to-screen matrix

Phase 1 mapping of every current backend HTTP route and WebSocket to the redesigned screens that must keep that capability. Paths and methods come from `backend/src/mtip/api/routes/*.py` as included by `backend/src/mtip/main.py`. This matrix invents no endpoints.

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
| GET | `/health` | none | wired: layout health label | EO-01, MO-01, AS-08 | yes |
| GET | `/ready` | none | wired: Overview | EO-01, MO-01, AS-08 | yes |
| GET | `/metrics` | none | unwired | MO-08 | yes |

## Auth

| Method | Path | Auth | Current UI | Target screens | Preserved |
|---|---|---|---|---|---|
| POST | `/api/v1/auth/login` | none | wired: inline forms on Overview, Trading, Risk, Settings, Alerts, Audit, Backtesting | AS-01, HW-10 | yes |
| GET | `/api/v1/auth/me` | bearer | unwired | AS-01, AS-03, AD-01 | yes |

## System and dashboard

| Method | Path | Auth | Current UI | Target screens | Preserved |
|---|---|---|---|---|---|
| GET | `/api/v1/system/status` | none | wired: Overview | EO-01, MO-01 | yes |
| GET | `/api/v1/system/subsystems` | none | wired: Overview | EO-01, MO-01, MO-07 | yes |
| GET | `/api/v1/system/config` | none | wired: Settings | AD-01, AD-02, MC-04 | yes |
| GET | `/api/v1/dashboard/status` | none | wired: layout and Overview | EO-01, NS-01 | yes |
| WS | `/api/v1/dashboard/ws` | none | wired: `LiveStatusBar` on every page | EO-01, NS-01, MO-01 | yes |

## Market, ingestion, chains

| Method | Path | Auth | Current UI | Target screens | Preserved |
|---|---|---|---|---|---|
| GET | `/api/v1/tokens` | none | helper unused | MI-01, MI-02, NS-02 | yes |
| GET | `/api/v1/tokens/{address}` | none | wired: `/tokens/[address]` | MI-03, AS-06, HW-09 | yes |
| GET | `/api/v1/pairs` | none | wired: Scanner | MI-01, MI-04 | yes |
| GET | `/api/v1/pairs/{pair_address}` | none | wired: `/pairs/[address]` | MI-05, MI-06 | yes |
| GET | `/api/v1/pools` | none | unwired | MI-06, MI-07 | yes |
| GET | `/api/v1/launches` | none | helper unused | MI-08 | yes |
| GET | `/api/v1/ingestion/status` | none | wired: Overview | EO-01, MC-01, MO-02 | yes |
| GET | `/api/v1/ingestion/checkpoints` | none | wired: Chains | MC-01, MO-02 | yes |
| GET | `/api/v1/adapters/health` | none | wired: Chains | MC-01, MC-02 | yes |
| GET | `/api/v1/integrity` | none | helper unused | EO-01, MC-01, MO-02 | yes |
| GET | `/api/v1/chains` | none | wired: Chains | MC-01 | yes |
| GET | `/api/v1/chains/analytics` | none | wired: Chains | MC-01, EO-02 | yes |

## Ledger

| Method | Path | Auth | Current UI | Target screens | Preserved |
|---|---|---|---|---|---|
| GET | `/api/v1/wallets` | none | unwired | LT-06, PA-04 | yes |
| GET | `/api/v1/positions` | none | unwired | LT-04, PA-03 | yes |
| GET | `/api/v1/orders` | none | unwired | LT-05 | yes |
| GET | `/api/v1/transactions` | none | unwired | LT-05, PA-05 | yes |
| GET | `/api/v1/portfolio` | none | wired: Portfolio | PA-01 | yes |
| GET | `/api/v1/audit/events` | bearer, `audit:read` | wired: Audit client fetch. Server helper `fetchAuditEvents` is unused and would 401 | MO-06, AS-04, AS-05 | yes |
| GET | `/api/v1/audit/verify` | bearer, `audit:read` | unwired. Audit page calls `/api/v1/aal/audit/verify` | MO-06 | yes |
| GET | `/api/v1/notifications` | none | unwired | NS-01 | yes |

## MCIE

| Method | Path | Auth | Current UI | Target screens | Preserved |
|---|---|---|---|---|---|
| GET | `/api/v1/mcie/status` | none | wired: Overview | EO-01, MI-09 | yes |
| GET | `/api/v1/mcie/scanner` | none | wired: Overview, Scanner | MI-01, EO-01, AS-07 | yes |
| GET | `/api/v1/mcie/launches` | none | wired: Launches | MI-08 | yes |
| GET | `/api/v1/mcie/security` | none | wired: Security | MI-09 | yes |
| GET | `/api/v1/mcie/security/{mint}` | none | helper unused | MI-03, MI-09 | yes |
| GET | `/api/v1/mcie/screening` | none | wired: Security | MI-09, AD-03 | yes |
| PUT | `/api/v1/mcie/screening` | bearer, `config:write` | wired: Settings | AD-03, HW-04 | yes |
| GET | `/api/v1/mcie/signals` | none | unwired | MI-09, OI-03 | yes |

## HTIS

| Method | Path | Auth | Current UI | Target screens | Preserved |
|---|---|---|---|---|---|
| GET | `/api/v1/htis/status` | none | wired: Overview | EO-01, WI-01 | yes |
| GET | `/api/v1/htis/wallets` | none | wired: Wallets | WI-01 | yes |
| POST | `/api/v1/htis/wallets` | bearer, `config:write` | unwired | WI-05, HW-05, HW-08 | yes |
| POST | `/api/v1/htis/wallets/import` | bearer, `config:write` | unwired | WI-06, HW-05 | yes |
| POST | `/api/v1/htis/wallets/{address}/tags` | bearer, `config:write` | unwired | WI-02, HW-04 | yes |
| POST | `/api/v1/htis/wallets/{address}/monitor` | bearer, `config:write` | unwired | WI-02, HW-03 | yes |
| GET | `/api/v1/htis/wallets/{address}` | none | wired: `/wallets/[address]` | WI-02 | yes |
| POST | `/api/v1/htis/wallets/{address}/reconstruct` | bearer, `config:write` | unwired | WI-02, WI-07, HW-03 | yes |
| GET | `/api/v1/htis/jobs` | none | unwired | WI-07 | yes |
| GET | `/api/v1/htis/watchlists` | none | unwired | WI-08 | yes |
| POST | `/api/v1/htis/watchlists` | bearer, `config:write` | unwired | WI-08, HW-05 | yes |
| POST | `/api/v1/htis/watchlists/{watchlist_id}/members` | bearer, `config:write` | unwired | WI-08, HW-05 | yes |
| GET | `/api/v1/htis/rankings` | none | wired: Traders | WI-04 | yes |
| GET | `/api/v1/htis/smart-money` | none | wired: Smart-Money | WI-03 | yes |

## WIE

| Method | Path | Auth | Current UI | Target screens | Preserved |
|---|---|---|---|---|---|
| GET | `/api/v1/wie/status` | none | wired: Overview | EO-01, WI-09 | yes |
| GET | `/api/v1/wie/clusters` | none | wired: Wallets, Graph | WI-01, WI-09 | yes |
| GET | `/api/v1/wie/clusters/{cluster_id}` | none | unwired | WI-10 | yes |
| GET | `/api/v1/wie/graph` | none | wired: Graph, including client filter refetch | WI-09 | yes |
| GET | `/api/v1/wie/wallets/{address}` | none | wired: `/wallets/[address]` | WI-02 | yes |
| GET | `/api/v1/wie/wallets/{address}/funding` | none | unwired | WI-02, WI-11 | yes |
| GET | `/api/v1/wie/wallets/{address}/reputation` | none | unwired | WI-02 | yes |
| GET | `/api/v1/wie/token-links` | none | unwired | WI-09, MI-03 | yes |

## MSE

| Method | Path | Auth | Current UI | Target screens | Preserved |
|---|---|---|---|---|---|
| GET | `/api/v1/mse/status` | none | wired: Overview | EO-01, OI-01 | yes |
| GET | `/api/v1/mse/strategies` | none | wired: Strategies | SR-01, OI-01 | yes |
| GET | `/api/v1/mse/strategies/{strategy_id}` | none | unwired | SR-02 | yes |
| PATCH | `/api/v1/mse/strategies/{strategy_id}` | bearer, `config:write` | unwired | SR-02, HW-04 | yes |
| GET | `/api/v1/mse/signals` | none | wired: Strategies | SR-01, OI-03 | yes |
| GET | `/api/v1/mse/regime` | none | wired: Strategies | OI-01, SR-01 | yes |
| GET | `/api/v1/mse/opportunities` | none | wired: Strategies | OI-01 | yes |
| GET | `/api/v1/mse/comparison` | none | wired: Strategies | SR-01, OI-01 | yes |
| GET | `/api/v1/mse/opportunities/{token_id}/history` | none | unwired | OI-02 | yes |

## MAE

| Method | Path | Auth | Current UI | Target screens | Preserved |
|---|---|---|---|---|---|
| GET | `/api/v1/agents/status` | none | helper unused | AC-01 | yes |
| GET | `/api/v1/mae/status` | none | wired: Overview, Trading, Agents | AC-01, AC-02, AC-03, AC-04, AC-05, AC-06, AC-07, EO-01, LT-01 | yes |
| GET | `/api/v1/mae/heartbeats` | none | unwired | AC-01, MO-01 | yes |
| GET | `/api/v1/mae/executions` | none | wired: Agents | AC-01, AC-09 | yes |
| GET | `/api/v1/mae/decisions` | none | wired: Agents | AC-01, AC-08 | yes |
| GET | `/api/v1/mae/decisions/{decision_id}` | none | unwired | AC-08 | yes |
| GET | `/api/v1/mae/proposals` | none | wired: Trading | LT-01, AC-01 | yes |
| GET | `/api/v1/mae/costs` | none | helper unused | AC-01, AC-02, AC-03, AC-04, AC-05, AC-06, AC-07 | yes |
| POST | `/api/v1/mae/runs` | bearer, `agent:invoke` or `config:write` | unwired | AC-01, HW-03 | yes |

## RME

| Method | Path | Auth | Current UI | Target screens | Preserved |
|---|---|---|---|---|---|
| GET | `/api/v1/rme/status` | none | wired: Overview, Trading, Risk | RG-01, EO-01, LT-01 | yes |
| GET | `/api/v1/rme/config` | none | unwired | RG-02, AD-04 | yes |
| PUT | `/api/v1/rme/config` | bearer, `config:write`, owner, MFA if enrolled | unwired | RG-02, AD-04, HW-04 | yes |
| GET | `/api/v1/rme/exposure` | none | unwired. Overview and Risk read exposure from `/rme/status` | RG-01, RG-03 | yes |
| GET | `/api/v1/rme/assessments` | none | wired: Risk | RG-04 | yes |
| GET | `/api/v1/rme/stops` | none | wired: Risk | RG-05 | yes |
| GET | `/api/v1/rme/trailing` | none | wired: Risk | RG-05 | yes |
| GET | `/api/v1/rme/mode` | none | unwired. Pages read mode from `/rme/status` | RG-01, LT-01 | yes |
| POST | `/api/v1/rme/mode/live` | bearer, `risk:override`, owner | unwired. UI activates live through `/deployment/activate-live` | LT-02, HW-06 | yes |
| POST | `/api/v1/rme/mode/paper` | bearer, `risk:override`, owner | wired: `RiskControls` | RG-01, LT-01, HW-06 | yes |
| POST | `/api/v1/rme/emergency` | bearer, `risk:override`, owner | wired: `RiskControls` | EO-03, RG-06, HW-06 | yes |
| POST | `/api/v1/rme/emergency/reset` | bearer, `risk:override`, owner | wired: `RiskControls` | RG-06, HW-06 | yes |
| GET | `/api/v1/rme/signer` | none | wired: Risk | RG-07, LT-03 | yes |
| POST | `/api/v1/rme/sign` | bearer, `signing:sign`; agents 403 | unwired. Operator UI must not become a general signing console; the capability stays on the signer boundary | LT-03, AS-04 | yes |
| GET | `/api/v1/rme/authorizations` | bearer, `trading:read` | unwired | RG-04, LT-03 | yes |

## HRE

| Method | Path | Auth | Current UI | Target screens | Preserved |
|---|---|---|---|---|---|
| GET | `/api/v1/hre/status` | none | wired: Overview, Backtesting | SR-03, EO-01 | yes |
| GET | `/api/v1/hre/coverage` | none | unwired. Backtesting reads coverage from `/hre/status` | SR-03 | yes |
| GET | `/api/v1/hre/replays` | none | wired: Backtesting | SR-03, SR-05 | yes |
| GET | `/api/v1/hre/backtests` | none | wired: Backtesting | SR-03 | yes |
| GET | `/api/v1/hre/backtests/{backtest_id}` | none | unwired | SR-04 | yes |
| POST | `/api/v1/hre/runs` | bearer, `config:write` | wired: `HreControls` | SR-03, HW-05, HW-07, HW-02 | yes |
| GET | `/api/v1/hre/paper` | none | wired: Paper | PT-01 | yes |
| GET | `/api/v1/hre/shadow` | none | wired: Paper | PT-02 | yes |
| POST | `/api/v1/hre/paper/runs` | bearer, `trading:execute` | unwired | PT-01, HW-03 | yes |
| POST | `/api/v1/hre/paper/validation` | bearer, `trading:execute` | unwired | PT-03, HW-07 | yes |

## MLE

| Method | Path | Auth | Current UI | Target screens | Preserved |
|---|---|---|---|---|---|
| GET | `/api/v1/mle/status` | none | wired: Overview, Trading, Portfolio | LT-01, EO-01, PA-01 | yes |
| GET | `/api/v1/mle/readiness` | none | unwired | LT-02, LT-03 | yes |
| GET | `/api/v1/mle/venues` | none | unwired | LT-03, MC-03 | yes |
| GET | `/api/v1/mle/quote` | none | wired: Portfolio | LT-03, PA-01 | yes |
| GET | `/api/v1/mle/orders` | none | wired: History | LT-05 | yes |
| GET | `/api/v1/mle/positions` | none | wired: Positions | LT-04, PT-01 | yes |
| GET | `/api/v1/mle/receipts` | none | wired: History | LT-05 | yes |
| GET | `/api/v1/mle/attempts` | none | unwired | LT-03, LT-05 | yes |
| GET | `/api/v1/mle/reconciliation` | none | unwired | LT-07, MO-05 | yes |
| GET | `/api/v1/mle/portfolio` | none | unwired | PA-01, LT-04 | yes |
| POST | `/api/v1/mle/execute` | bearer, `trading:execute`, owner; agents 403 | unwired. Live broadcast is currently blocked; the screen must keep the gated action and the blocked state | LT-03, HW-06 | yes |

## TAE

| Method | Path | Auth | Current UI | Target screens | Preserved |
|---|---|---|---|---|---|
| GET | `/api/v1/tae/status` | none | wired: Overview, History, Portfolio, Analytics | PA-01, PA-02, EO-01 | yes |
| GET | `/api/v1/tae/portfolio` | none | helper unused | PA-01 | yes |
| GET | `/api/v1/tae/performance` | none | unwired | PA-02 | yes |
| GET | `/api/v1/tae/costs` | none | unwired | PA-02, LT-05 | yes |
| GET | `/api/v1/tae/attribution` | none | wired: Strategies, Analytics | PA-02, SR-01 | yes |
| GET | `/api/v1/tae/agents` | none | wired: Analytics | PA-02, AC-01 | yes |
| POST | `/api/v1/tae/runs` | bearer, `config:write` | unwired | PA-02, HW-03 | yes |

## AAL

| Method | Path | Auth | Current UI | Target screens | Preserved |
|---|---|---|---|---|---|
| GET | `/api/v1/aal/status` | none | wired: Overview, Alerts, Monitoring | NS-01, MO-01, EO-01 | yes |
| GET | `/api/v1/aal/alerts` | none | unwired. Alerts page uses the status snapshot | NS-01 | yes |
| GET | `/api/v1/aal/events` | none | unwired. Alerts page uses events embedded in status | NS-03 | yes |
| GET | `/api/v1/aal/health` | none | wired: Monitoring | MO-01 | yes |
| GET | `/api/v1/aal/reports` | none | helper unused. Alerts page lists reports embedded in status | NS-04 | yes |
| GET | `/api/v1/aal/telegram` | none | unwired | NS-05, AD-05 | yes |
| GET | `/api/v1/aal/audit/verify` | bearer, `audit:read` | wired: Audit | MO-06 | yes |
| POST | `/api/v1/aal/alerts/{alert_id}/ack` | bearer, `trading:read` | wired: Alerts | NS-01, HW-01, HW-03 | yes |
| POST | `/api/v1/aal/alerts/{alert_id}/resolve` | bearer, `config:write` | wired: Alerts | NS-01, HW-03 | yes |
| POST | `/api/v1/aal/runs` | bearer, `config:write` | unwired | MO-01, HW-03 | yes |
| WS | `/api/v1/aal/ws` | none | wired: Alerts | NS-01, NS-03 | yes |

## Deployment

| Method | Path | Auth | Current UI | Target screens | Preserved |
|---|---|---|---|---|---|
| GET | `/api/v1/deployment/readiness` | optional bearer | wired: Trading, Risk, Settings | LT-02, RG-01, AD-02 | yes |
| GET | `/api/v1/deployment/status` | none | wired: Settings | AD-02, MO-03 | yes |
| POST | `/api/v1/deployment/activate-live` | bearer, `risk:override`, owner, MFA, confirmation `ACTIVATE LIVE TRADING` | wired: `RiskControls` | LT-02, HW-06 | yes |
| PUT | `/api/v1/deployment/controls` | bearer, `config:write`, owner, MFA if enrolled | unwired | AD-02, HW-04 | yes |
| GET | `/api/v1/deployment/dlq` | bearer, `system:read` | unwired | MO-04, AS-04 | yes |
| POST | `/api/v1/deployment/dlq/replay` | bearer, `config:write`, owner, MFA if enrolled | unwired | MO-04, HW-06 | yes |
| GET | `/api/v1/deployment/rpc` | none | unwired | MC-03, MO-03 | yes |
| POST | `/api/v1/deployment/reconcile` | bearer, `trading:read` | unwired | MO-05, HW-03 | yes |
| GET | `/api/v1/deployment/reconciliation` | none | unwired | MO-05 | yes |

## Security

| Method | Path | Auth | Current UI | Target screens | Preserved |
|---|---|---|---|---|---|
| GET | `/api/v1/security/status` | bearer, `system:read` | unwired | AD-06, AS-04 | yes |
| POST | `/api/v1/security/mfa/enroll` | bearer, `config:write`, owner | wired: Settings | AD-06, AS-02, HW-05 | yes |
| POST | `/api/v1/security/mfa/confirm` | bearer, `config:write`, owner | wired: Settings | AD-06, AS-02, HW-03 | yes |
| POST | `/api/v1/security/vault` | bearer, `config:write`, owner, MFA | unwired | AD-07, HW-05 | yes |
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

Wired reads and writes are the subset the terminal already calls. Everything else is a backend capability the replacement must surface on the target screen, including operator actions that today exist only as API routes: wallet onboarding, watchlists, strategy enablement, paper runs and validation, MAE/TAE/AAL cycles, risk-config edits, deployment controls, DLQ, RPC, reconciliation, vault write, MLE readiness/venues/attempts, and the dedicated ledger and audit-verify reads.

`POST /api/v1/rme/sign` and `POST /api/v1/mle/execute` stay owner/signer gated. Agents remain unable to sign or broadcast. The redesigned UI must show those gates. It must not add a bypass.
