# Existing application audit

Phase 1 of the MTIP UI/UX redesign. This document inventories the current `frontend/` and `backend/` surfaces before any UI replacement. It does not implement screens, change API contracts, or start the Next.js replacement.

Baseline commit at audit start: `73a414f9efe555f776594793d683355dbb99a531` (`fix(ci): skip live-row assertions when ingested market data is absent`). Platform version `1.0.0`, phase 15. Final acceptance decision remains **NOT YET ACCEPTED — BLOCKED / PARTIAL** (14 PASS, 4 PARTIAL, 2 BLOCKED). Paper trading is the safe default. Live signing and broadcast stay fail-closed.

Companion documents:

- [`endpoint-to-screen-matrix.md`](endpoint-to-screen-matrix.md) — every backend route mapped to target screens
- [`screen-completion-register.md`](screen-completion-register.md) — master screen tracking register

## 1. Frontend architecture

### Framework and build

| Item | Current value |
|---|---|
| Framework | Next.js `15.5.31` App Router |
| UI library | React `19.0.0`, React DOM `19.0.0` |
| Language | TypeScript `5.7.2`, `strict: true` |
| Package name | `mtip-terminal` `0.1.0` |
| Node | 22 (Docker `node:22-alpine`) |
| Output | `output: "standalone"` |
| React strict mode | enabled |
| Powered-by header | disabled |
| Path alias | `@/*` → `frontend/src/*` |
| Rendering | every page sets `export const dynamic = "force-dynamic"` |
| Server fetch cache | `cache: "no-store"` |
| Scripts | `dev`, `build`, `start`, `lint` (`next lint`), `typecheck` (`tsc --noEmit`), `test` (`node --test tests/*.test.mjs`), `test:e2e` (Playwright) |
| Unit tests | `frontend/tests/nav.test.mjs` (navigation inventory) |
| E2E | `frontend/e2e/phase14.spec.mjs`, `frontend/e2e/phase15.spec.mjs`; Playwright Chrome, base URL `http://localhost:3000`, viewport 1440×1100 |
| Container health | `GET /api/health` on the Next.js app returns `{status:"ok", service:"mtip-terminal"}` |
| Public assets | `frontend/public/favicon.svg`; `/favicon.ico` redirects to `/favicon.svg` |
| API base | server: `API_INTERNAL_URL` or `NEXT_PUBLIC_API_URL` or `http://localhost:8000`; browser: `NEXT_PUBLIC_API_URL` or `http://localhost:8000` |

There is no `middleware.ts`, no route groups, no loading UI, no error boundary, and no `global-error`.

### Styling system

Tailwind CSS `3.4.17` with a custom `terminal` palette in `frontend/tailwind.config.ts`:

| Token | Value |
|---|---|
| `terminal.bg` | `#07090c` |
| `terminal.panel` | `#0d1117` |
| `terminal.line` | `#1c2430` |
| `terminal.muted` | `#8b98a8` |
| `terminal.text` | `#e6edf5` |
| `terminal.accent` | `#d4a017` |
| `terminal.up` | `#3fb950` |
| `terminal.down` | `#f85149` |
| `terminal.info` | `#58a6ff` |

Fonts are declared as IBM Plex Sans / IBM Plex Mono with system fallbacks. `globals.css` forces a dark color scheme, sets body background and text, and defines `.terminal-table` with `white-space: nowrap`. There is no component library, no icon set, no design-token package, and no light theme.

### State and data fetching

There is no React Query, SWR, Zustand, Redux, or other client store.

- Server components call `frontend/src/lib/api.ts`. Helpers send `Accept: application/json` and **no** `Authorization` header.
- Client components (`RiskControls`, `HreControls`, `AlertsCenter`, `AuditLog`, `SystemConfig`, `SecurityPanel`, `RelationshipGraph`, `LiveStatusBar`) call the API from the browser.
- Bearer tokens live only in component `useState`. They are not written to cookies, `localStorage`, or a shared session.
- Each privileged form logs in again with email and password. The default email field is `owner@localhost`.
- `getJsonOrNull` treats HTTP 404 as `null` for token, pair, and wallet detail.
- Failed server fetches become `EmptyState` with title `Backend unavailable`.
- Several typed helpers exist in `api.ts` and are never imported by a page: `fetchAuditEvents`, `fetchMcieSecurityMint`, `fetchTaePortfolio`, `fetchAgentStatus`, `fetchMaeCosts`, `fetchIntegrity`, `fetchTokens`, `fetchLaunches`, `fetchAalReports`.

### Routing

App Router files:

| File | Role |
|---|---|
| `frontend/src/app/layout.tsx` | Root layout. Loads health label and dashboard snapshot, wraps children in `TerminalShell`. |
| `frontend/src/app/page.tsx` | Overview Dashboard at `/`. |
| `frontend/src/app/[slug]/page.tsx` | Single renderer for every other nav section. Unknown slugs call `notFound()`. |
| `frontend/src/app/tokens/[address]/page.tsx` | Token detail. |
| `frontend/src/app/pairs/[address]/page.tsx` | Pair detail, including an inline pool block. |
| `frontend/src/app/wallets/[address]/page.tsx` | Wallet detail. |
| `frontend/src/app/not-found.tsx` | Generic `Section not found` empty state. |
| `frontend/src/app/api/health/route.ts` | Frontend process health, not a backend proxy. |

Navigation is defined in `frontend/src/lib/nav.ts` as `NAV_SECTIONS` (23 items). The master build prompt section 6 lists 21 terminal sections. Phase 11 and Phase 12 added Performance Analytics (`/analytics`) and System Health (`/monitoring`).

There are no nested layout routes under a section, no query-param driven views, and no client-side router transitions beyond Next.js `Link`. The mobile nav uses `window.location.href`.

## 2. Current UI inventory

### Layout

`TerminalShell` is the only layout:

- Desktop (`md` and up): fixed 18rem left sidebar listing all 23 sections with two-digit indexes.
- Header: phase label, product subtitle, health label.
- `LiveStatusBar`: market reliability, agent runtime, health, live PnL, WebSocket state, unacknowledged alert count.
- Mobile (below `md`): sidebar hidden; a `<select>` lists the 23 sections.
- Main content: padded page body.

Detail routes (`/tokens/...`, `/pairs/...`, `/wallets/...`) render inside the same shell. The sidebar active state matches `pathname === section.href` only, so detail pages do not highlight a parent section. The mobile select falls back to `/` when the path is not an exact nav href.

### Visible pages (23 nav sections)

| # | Route | Label | Current content | Completeness |
|---|---|---|---|---|
| 01 | `/` | Overview Dashboard | Status tiles for market, scores, wallets, live PnL, mode, version, integrity, MCIE, HTIS, WIE, MSE, MAE, HRE, MLE, TAE, AAL, RME; readiness pills; subsystem table; top 12 scanner rows; inline `RiskControls` | Partial operational dashboard |
| 02 | `/scanner` | Live Token Scanner | MCIE scanner table plus ingested pair table; links to token and pair detail | Read-only tables |
| 03 | `/launches` | New Token Launches | Launch table with launchpad, deployer, migration, verdict | Read-only table |
| 04 | `/security` | Token Security Intelligence | Screening thresholds as JSON; security check table | Read-only; thresholds edited only on Settings |
| 05 | `/smart-money` | Smart-Money Tracker | Qualified wallet table | Read-only |
| 06 | `/wallets` | Wallet Intelligence | Wallet table plus cluster summary table. Nav copy mentions onboarding; no onboarding form exists | Read-only; onboarding absent |
| 07 | `/graph` | Wallet Relationship Graph | Client SVG/layout graph with verified / probable / weak filters and cluster list | Interactive filter only; no cluster drill-down route |
| 08 | `/traders` | Trader Rankings | Ranked wallet table | Read-only |
| 09 | `/strategies` | Strategy Management | Regime, comparison, strategy table, rule JSON, TAE strategy attribution, signals, opportunity scores | Read-only; no enable/disable control |
| 10 | `/trading` | Autonomous Trading | Mode, MAE runtime, Grok configured flag, proposal count, MLE gate, live-readiness gate, `RiskControls`, proposal table | Partial; proposals are a table, not a review workflow |
| 11 | `/positions` | Open Positions | Live position table and paper position table | Read-only; no position detail |
| 12 | `/history` | Trade History | Live TAE cost panel, MLE orders, receipts | Read-only; no order or receipt detail |
| 13 | `/portfolio` | Portfolio Management | Live PnL, live positions, broadcast flag, four TAE books, Jupiter quote preview, live and paper balances | Read-only books |
| 14 | `/analytics` | Performance Analytics | Four TAE books; strategy, wallet, chain, and agent attribution | Read-only |
| 15 | `/risk` | Risk Management | Mode, exposure, capital, signer, readiness gate, `RiskControls`, limits JSON, assessments, stop-loss events, trailing-stop events | Partial; limits are display-only |
| 16 | `/backtesting` | Historical Backtesting | Coverage tiles, `HreControls`, replay table, backtest table | Launch form only; no backtest detail |
| 17 | `/paper` | Paper Trading | Paper cash/equity/PnL, shadow PnL, paper positions, paper trades, shadow trades | Read-only; no paper run or validation control |
| 18 | `/chains` | Multi-Chain Analytics | Adapter tiles, chain analytics table, chain registry, ingestion checkpoints | Read-only |
| 19 | `/agents` | Agent Monitoring | Runtime, heartbeat, tokens, cost, six agent cards, decisions table, executions table | Cards are not detail views |
| 20 | `/alerts` | Alerts Center | Counts, Telegram state, inline login, ack/resolve, reports from AAL snapshot, event history; `WS /api/v1/aal/ws` | Partial workflow |
| 21 | `/audit` | Audit Logs | Inline login, chain verification, last 50 events | Auth-gated table |
| 22 | `/monitoring` | System Health | Overall health, stale workers, unmanaged-risk flag, worker pills, AAL heartbeat | Read-only |
| 23 | `/settings` | System Configuration | Mode, capital, deployment, Grok, Telegram, `SecurityPanel`, `RiskControls`, risk defaults, screening form, integration table, readiness gate, deployment status | Partial admin surface |

### Nested and detail routes

| Route | Data | What is shown | What is missing |
|---|---|---|---|
| `/tokens/[address]` | `GET /api/v1/tokens/{address}` | Price, volume, liquidity, verdict, five security checks, optional launch, pair links | Opportunity history, MCIE mint report route, charts, related wallets |
| `/pairs/[address]` | `GET /api/v1/pairs/{pair_address}` | Base price/volume/verdict, token links, inline pool address / DEX / LP lock / burn | Dedicated pool route, pool list, liquidity history |
| `/wallets/[address]` | `GET /api/v1/htis/wallets/{address}` and `GET /api/v1/wie/wallets/{address}` | Reconstruction, realized PnL, completeness, profitable flag, cluster membership, token links | Funding graph, reputation endpoint, tags, monitor toggle, reconstruct action, watchlists |

There is no `/pools/[address]`, `/agents/[name]`, `/strategies/[id]`, `/backtests/[id]`, `/clusters/[id]`, `/orders/[id]`, or `/decisions/[id]`.

### Forms

All forms are inline panels on the page. None open a modal or drawer.

| Form | Location | Fields | Backend calls |
|---|---|---|---|
| Operational mode controls | Overview, Trading, Risk, Settings | Email, password, reason, MFA code, confirmation phrase | `POST /api/v1/auth/login`, then `POST /api/v1/rme/emergency`, `POST /api/v1/rme/emergency/reset`, `POST /api/v1/deployment/activate-live`, `POST /api/v1/rme/mode/paper` |
| Historical research launch | Backtesting | Email, password, kind, family | `POST /api/v1/auth/login`, `POST /api/v1/hre/runs` |
| Alert acknowledgement | Alerts | Email, password; Ack and Resolve buttons | `POST /api/v1/auth/login`, `POST /api/v1/aal/alerts/{id}/ack`, `POST /api/v1/aal/alerts/{id}/resolve` |
| Audit unlock | Audit | Email, password | `POST /api/v1/auth/login`, `GET /api/v1/audit/events?limit=50`, `GET /api/v1/aal/audit/verify` |
| Screening thresholds | Settings | Email, password, top-10 holder max pct, min 60m volume | `POST /api/v1/auth/login`, `PUT /api/v1/mcie/screening` |
| MFA and vault rotation | Settings | Email, password, MFA code | `POST /api/v1/auth/login`, `POST /api/v1/security/mfa/enroll`, `POST /api/v1/security/mfa/confirm`, `POST /api/v1/security/secrets/rotate` |
| Graph strength filter | Graph | Verified / Probable+ / All tiers buttons | `GET /api/v1/wie/graph` |

HRE kind options: `strategy`, `wallet_follow`, `walk_forward`, `monte_carlo`, `regime`, `replay`. Family options: `independent`, `smart_money`, `hybrid`.

### Modals, drawers, and overlays

None. There is no dialog, sheet, drawer, toast, confirm step, or results overlay. Destructive or privileged actions submit from the same inline form that collected credentials. MFA enrollment prints the secret once in the page body.

### Components

| Component | Kind | Used by |
|---|---|---|
| `TerminalShell` | Client layout | Root layout |
| `LiveStatusBar` | Client, dashboard WebSocket | Shell |
| `EmptyState` | Presentational fail-closed empty/error block | Pages and several client panels |
| `StatusPill` | Presentational status chip | Overview, System Health |
| `RiskControls` | Client form | Overview, Trading, Risk, Settings |
| `LiveReadinessGate` | Server presentational | Trading, Risk, Settings |
| `HreControls` | Client form | Backtesting |
| `AlertsCenter` | Client, AAL WebSocket | Alerts |
| `AuditLog` | Client | Audit |
| `SystemConfig` | Client | Settings |
| `SecurityPanel` | Client | Settings |
| `SystemHealth` | Server presentational | Monitoring |
| `RelationshipGraph` | Client graph | Graph |

Local presentational helpers inside `[slug]/page.tsx`: `TaeBookPanel`, `MetricTile`, `TaeAttributionTable`, `PositionTable`, `BalanceTable`, `WalletTable`.

### Responsive behavior

| Viewport | Current behavior |
|---|---|
| Desktop (`md`+, Tailwind 768px) | Sidebar visible; some grids use `md:grid-cols-2/3/4` and `xl:grid-cols-4` |
| Tablet | No dedicated breakpoint. At 768px the desktop sidebar appears; below that the mobile select appears |
| Mobile | Sidebar hidden; 23-item `<select>`; tables scroll horizontally because cells are `nowrap` |
| Touch | Buttons and inputs are usable but not sized as a mobile control system |
| Graph | Fixed layout coordinates; no responsive graph chrome |

Playwright runs only at 1440×1100. There is no tablet or mobile visual coverage.

## 3. Backend surfaces exposed to the UI

The API is a FastAPI modular monolith. Interactive docs are at `/docs`. Route modules are included from `backend/src/mtip/main.py`. This audit counted **146** route handlers: 141 REST routes under `/api/v1/...` or health, plus 3 health routes and 2 WebSockets. The exact list is in the endpoint matrix.

Most `GET` routes under `/api/v1` do **not** require a bearer token. The current terminal therefore server-renders operational data without a session. Mutating routes, audit reads, security status, DLQ inspection, and risk authorizations require authentication.

### Health (no auth)

| Method | Path | Current UI |
|---|---|---|
| GET | `/health` | Layout health label |
| GET | `/ready` | Overview readiness pills |
| GET | `/metrics` | Not called by the terminal |

### WebSockets (no auth on accept)

| Path | Message types | Current UI |
|---|---|---|
| `WS /api/v1/dashboard/ws` | `dashboard.snapshot`, `dashboard.error` (`snapshot_unavailable`) | `LiveStatusBar` on every page. Snapshot interval about 2s; error backoff up to 15s |
| `WS /api/v1/aal/ws` | `aal.snapshot`, `aal.error` (`snapshot_unavailable`) | `AlertsCenter` on `/alerts` |

Both sockets accept without a bearer token and push the same payloads as the corresponding status GET.

### Authentication, RBAC, and MFA

Login: `POST /api/v1/auth/login` with email and password. Success returns `access_token`, `token_type=bearer`, and `roles`. Failure returns 401 `invalid credentials`. Session inspection: `GET /api/v1/auth/me` (bearer required). The terminal never calls `/me`.

Roles and permissions (`backend/src/mtip/security/rbac.py`):

| Role | Permissions |
|---|---|
| owner | all: `system:read`, `audit:read`, `config:write`, `trading:read`, `trading:execute`, `risk:override`, `signing:sign`, `agent:invoke` |
| operator | `system:read`, `audit:read`, `trading:read`, `config:write` |
| viewer | `system:read`, `audit:read`, `trading:read` |
| agent | `system:read`, `trading:read`, `agent:invoke`. Agents cannot sign or broadcast |
| signer | `signing:sign` only |

Owner-only checks (`owner role required`) apply to live activation, RME config updates, live/paper mode changes that call `_require_owner`, emergency controls, security MFA/vault/rotate, deployment controls, DLQ replay, and `POST /api/v1/mle/execute`.

MFA:

- Enroll: `POST /api/v1/security/mfa/enroll` (owner, `config:write`). Returns a secret once.
- Confirm: `POST /api/v1/security/mfa/confirm` with TOTP code.
- Live activation requires MFA, confirmation phrase `ACTIVATE LIVE TRADING`, `MTIP_LIVE_TRADING_ENABLED=true`, signer enabled, active trading wallet key, and Redis `mtip:signer:ready == "ready"`.
- Replayed MFA codes return 409.
- Vault write and secret rotation require a current MFA code.
- Deployment controls and DLQ replay require MFA when enrollment is already complete.

HTTP outcomes the UI must represent: 400 invalid payload, 401 missing/invalid auth or MFA, 403 missing permission or agent sign/broadcast, 404 not found, 409 live gate / MFA replay / mode conflict / signer disabled, 429 rate limit, 500 unexpected failure, 502 signer invalid payload, 503 signer unreachable or dependency down. Fail-closed payload states include `unavailable`, `unverified`, `unconfigured`, `incomplete`, `blocked`, `not_ready`, `insufficient_sample`, `insufficient_coverage`, `degraded_no_xai_key`, `fallback_suspended`.

Current UI auth gaps: no login page, no session persistence, no logout, no role display, no 401/403 page, no permission-restricted route, and no distinction between viewer, operator, and owner beyond whatever the API returns after a form submit.

### Background worker statuses exposed to the UI

AAL health aggregates Redis heartbeats (`backend/src/mtip/aal/types.py`):

| Worker | Heartbeat key | Shown on |
|---|---|---|
| ingestion | `mtip:ingestion:heartbeat` | `/monitoring` via `GET /api/v1/aal/health` |
| mcie | `mtip:mcie:heartbeat` | monitoring; overview MCIE tile |
| htis | `mtip:htis:heartbeat` | monitoring |
| wie | `mtip:wie:heartbeat` | monitoring; overview WIE tile |
| mse | `mtip:mse:heartbeat` | monitoring; overview MSE tile |
| mae | `mtip:mae:heartbeat` | monitoring; overview and agents |
| rme | `mtip:rme:heartbeat` | monitoring; overview RME tile |
| hre | `mtip:hre:heartbeat` | monitoring; overview and backtesting |
| mle | `mtip:mle:heartbeat` | monitoring; trading |
| tae | `mtip:tae:heartbeat` | monitoring; analytics |
| aal | `mtip:aal:heartbeat` | monitoring |
| signer | `mtip:signer:heartbeat` | monitoring; risk signer status is a separate `GET /api/v1/rme/signer` |
| deployment | `mtip:deployment:heartbeat` | monitoring; settings deployment heartbeat |

`GET /api/v1/aal/health` also returns `stale_workers` and `portfolio_unmanaged_risk` when RME, MAE, or MLE is stale. Overview additionally shows subsystem rows from `GET /api/v1/system/subsystems` and dependency checks from `GET /ready`. Ingestion checkpoints appear on `/chains`. MAE agent heartbeats appear as cards on `/agents` from `GET /api/v1/mae/status`. Dedicated `GET /api/v1/mae/heartbeats` and `GET /api/v1/agents/status` are not called.

Signer readiness for live trading is Redis `mtip:signer:ready`, surfaced through RME signer status and the deployment readiness gate. The current stack reports paper mode, live disabled, signer not ready, and broadcast blocked.

## 4. Gap analysis

The current terminal is a read-mostly operations console. The redesign scope is a complete operator product: executive overview, intelligence workspaces, six-agent command center, risk, research, paper, live execution, portfolio, multi-chain, monitoring, admin, notifications, search, hidden workflows, and auth/system states, across desktop, tablet, and mobile.

### 4.1 Current 23 sections versus the 21-section master prompt

All 21 master-prompt sections exist as routes. Performance Analytics and System Health also exist. Existence is not completeness.

| Master / current section | Present as a page | Incomplete relative to an operator workflow |
|---|---|---|
| Overview Dashboard | yes | Tiles and one scanner slice; no drill-down model, no time range, no role-aware actions |
| Live Token Scanner | yes | No filters, sort, saved views, or pool list (`GET /api/v1/pools` unused) |
| New Token Launches | yes | Table only; raw `GET /api/v1/launches` unused (page uses MCIE launches) |
| Token Security Intelligence | yes | Thresholds shown as JSON; mint-level `GET /api/v1/mcie/security/{mint}` unused |
| Smart-Money Tracker | yes | Table only |
| Wallet Intelligence | yes | Onboarding, import, tags, monitor, reconstruct, jobs, and watchlists have APIs and no UI |
| Wallet Relationship Graph | yes | No cluster detail route; cluster rows are not links |
| Trader Rankings | yes | Table only |
| Strategy Management | yes | No strategy detail route; `PATCH /api/v1/mse/strategies/{id}` unused |
| Autonomous Trading | yes | No proposal review, no MAE run trigger, no execution attempt view |
| Open Positions | yes | No position detail; ledger `GET /api/v1/positions` unused |
| Trade History | yes | No order detail; attempts, transactions, and ledger orders unused |
| Portfolio Management | yes | Books shown; `GET /api/v1/tae/portfolio`, `/performance`, `/costs`, `/mle/portfolio` unused as dedicated views |
| Risk Management | yes | Limits display-only; `PUT /api/v1/rme/config`, exposure GET, mode GET, authorizations unused |
| Historical Backtesting | yes | No `GET /api/v1/hre/backtests/{id}` detail; coverage GET unused as its own view |
| Paper Trading | yes | `POST /api/v1/hre/paper/runs` and `POST /api/v1/hre/paper/validation` unused |
| Multi-Chain Analytics | yes | No chain detail; RPC failover `GET /api/v1/deployment/rpc` unused |
| Agent Monitoring | yes | No individual agent view; decision detail, costs, heartbeats, and MAE runs unused |
| Alerts Center | yes | Snapshot-driven; dedicated alerts/events/reports/telegram GETs unused; no AAL cycle trigger |
| Audit Logs | yes | Last 50 events; `GET /api/v1/audit/verify` unused (UI uses AAL verify) |
| System Configuration | yes | Many admin writes unused: vault store, deployment controls, DLQ, reconcile, RME config |
| Performance Analytics (added) | yes | Read-only attribution |
| System Health (added) | yes | Heartbeat pills only |

### 4.2 Missing screens

These redesign screens have no current route:

- Login, logout, and session expiry
- MFA challenge as its own step (today MFA is a field on the mode form)
- Permission-restricted / 403 state
- Unauthenticated / 401 state
- Dedicated 404 that distinguishes unknown section from missing token/pair/wallet (detail pages use empty states; unknown slugs use `not-found`)
- Backend-unavailable as a system state distinct from empty data (today both use `EmptyState`)
- Global command palette / Cmd-K search
- Individual agent detail for Scout, Filter, Analyst, Risk, Executor, and Logger
- Agent decision detail
- Strategy detail and edit
- Opportunity detail and score history
- Pool list and pool detail
- Cluster detail
- Wallet onboarding, import, watchlists, reconstruction jobs
- Backtest detail
- Paper validation run and results
- Order, receipt, and execution-attempt detail
- Live execution console (quote, venues, attempts, gated execute)
- Signer and authorization ledger
- DLQ inspection and replay
- RPC failover
- Reconciliation
- Vault write
- Deployment controls editor
- Risk config editor
- Notification inbox distinct from the alerts table
- Telegram delivery attempts
- Scheduled report detail
- Metrics / observability ( `/metrics` is unused by the UI)

### 4.3 Incomplete screens

Every current page is incomplete relative to the redesign. The highest-gap operational pages:

- **Wallet Intelligence** advertises onboarding and has none.
- **Strategy Management** shows enablement and cannot change it.
- **Paper Trading** shows the book and cannot start a paper cycle or validation.
- **Agent Monitoring** shows six cards and cannot open one agent.
- **Pair detail** shows a pool block and has no pool workspace.
- **Settings** concentrates MFA, screening, mode, and deployment into one long page and still omits vault write, DLQ, RPC, reconciliation, and risk-limit edits.
- **Audit** requires a fresh login on every visit and shows 50 rows.
- **Alerts** can ack/resolve after a local login and does not persist that session.

### 4.4 Hidden operational workflows

| Workflow | Current state |
|---|---|
| Review modal | Absent. Proposals, alerts, and assessments are table rows |
| Create modal | Absent. HRE launch and screening update are inline forms |
| Edit modal | Absent. No strategy edit, risk-limit edit, or deployment-control edit |
| Confirm modal | Absent. Live activation uses a confirmation phrase field, with no review step |
| Results modal | Absent. HRE launch prints a one-line status; MFA secret is inline text |
| Onboarding forms | Absent for wallets, watchlists, and first-run owner setup |
| Global Cmd-K search | Absent. No search field anywhere in the shell |
| Individual agent detail | Absent |
| Pair detail | Present, partial |
| Pool detail | Inline block on pair detail only; `GET /api/v1/pools` unused |
| Cluster detail | Absent; `GET /api/v1/wie/clusters/{cluster_id}` unused |
| Auth states | Inline login repeated on five surfaces; token discarded on navigation |
| Error states | `EmptyState` for fetch failure, empty data, and some action errors |
| Permission-restricted states | Absent. A viewer can open every page; writes fail only after submit |

### 4.5 Responsive gaps

- One breakpoint (`md`). No tablet layout.
- Mobile navigation is a select of 23 labels, and it cannot represent detail routes.
- Wide tables depend on horizontal scroll.
- The relationship graph is not adapted for small screens.
- Header, status bar, and forms wrap, but there is no mobile action pattern for emergency stop or live activation.
- No skip link, no focus-visible system beyond browser defaults, and no documented keyboard model. Cmd-K is absent.

### 4.6 Capability honesty the replacement UI must keep

The replacement must not present these as production-ready:

- Live signing and broadcasting: **BLOCKED** (no funded wallet / live signing key; no live or testnet broadcast)
- Six-agent handoffs: **PARTIAL** (Grok unset falls back; proposals can be suspended)
- Historical backtesting: **PARTIAL** (closed simulated trade sample is not established as a completed live-quality result)
- Automated position management: **PARTIAL** (stop-loss and trailing exist; distinct take-profit is not implemented)
- Multi-chain: **PARTIAL** (Solana and seven EVM chains are execution-supported; Sui, Aptos, TON, and Tron are reachability-only)
- Telegram: unconfigured until both bot token and chat id exist; sent receipts require a provider message id
- Paper, shadow, and simulated PnL are never live profit
- Missing prices, scores, fills, and PnL stay unavailable, unverified, unconfigured, or insufficient_sample

## 5. Frontend source inventory

Application source under `frontend/src` (24 TypeScript/TSX files):

- `app/layout.tsx`, `app/page.tsx`, `app/[slug]/page.tsx`, `app/not-found.tsx`, `app/globals.css`
- `app/tokens/[address]/page.tsx`, `app/pairs/[address]/page.tsx`, `app/wallets/[address]/page.tsx`
- `app/api/health/route.ts`
- `lib/api.ts`, `lib/nav.ts`
- `components/TerminalShell.tsx`, `LiveStatusBar.tsx`, `EmptyState.tsx`, `StatusPill.tsx`, `RiskControls.tsx`, `LiveReadinessGate.tsx`, `HreControls.tsx`, `AlertsCenter.tsx`, `AuditLog.tsx`, `SystemConfig.tsx`, `SecurityPanel.tsx`, `SystemHealth.tsx`, `RelationshipGraph.tsx`

Config: `package.json`, `tsconfig.json`, `next.config.ts`, `tailwind.config.ts`, `postcss.config.mjs`, `eslint.config.mjs`, `playwright.config.mjs`, `Dockerfile`.

## 6. Phase 1 boundary

This audit is the baseline for the later frontend replacement. No screen in the completion register is implemented by this phase. The next implementation run is expected to receive Flowstep design tokens and screen specs. Until then, the current terminal remains the operator UI, and every backend capability listed in the endpoint matrix remains in force.
