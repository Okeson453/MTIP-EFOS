# API reference

Base URL: `http://localhost:8000`. Interactive docs: `/docs`. Most `/api/v1/*` routes require a bearer token. Health routes do not.

## Health

| Method | Path | Auth |
|---|---|---|
| GET | `/health` | no |
| GET | `/ready` | no |
| GET | `/metrics` | no |

## Auth and system

| Method | Path |
|---|---|
| POST | `/api/v1/auth/login` |
| GET | `/api/v1/auth/me` |
| GET | `/api/v1/system/status` |
| GET | `/api/v1/system/subsystems` |
| GET | `/api/v1/system/config` |

## Market, ingestion, chains, ledger

| Method | Path |
|---|---|
| GET | `/api/v1/tokens`, `/api/v1/tokens/{address}` |
| GET | `/api/v1/pairs`, `/api/v1/pairs/{pair_address}` |
| GET | `/api/v1/pools`, `/api/v1/launches` |
| GET | `/api/v1/ingestion/status`, `/api/v1/ingestion/checkpoints` |
| GET | `/api/v1/adapters/health`, `/api/v1/integrity` |
| GET | `/api/v1/chains`, `/api/v1/chains/analytics` |
| GET | `/api/v1/wallets`, `/positions`, `/orders`, `/transactions`, `/portfolio` |
| GET | `/api/v1/audit/events`, `/api/v1/audit/verify`, `/api/v1/notifications` |
| GET | `/api/v1/dashboard/status` |
| WS | `/api/v1/dashboard/ws` |

## Intelligence

| Prefix | Representative paths |
|---|---|
| `/api/v1/mcie` | `/status`, `/scanner`, `/launches`, `/security`, `/security/{mint}`, `/screening`, `/signals` |
| `/api/v1/htis` | `/status`, `/wallets`, `/rankings`, `/smart-money`, `/jobs`, `/watchlists` |
| `/api/v1/wie` | `/status`, `/clusters`, `/graph`, `/wallets/{address}`, `/token-links` |
| `/api/v1/mse` | `/status`, `/strategies`, `/signals`, `/regime`, `/selection`, `/tournament`, `/opportunities`, `/comparison` |
| `/api/v1/mae` | `/status`, `/heartbeats`, `/executions`, `/decisions`, `/challenges`, `/proposals`, `/costs`, `POST /runs` |
| `/api/v1/agents/status` | agent runtime summary |
| `/api/v1/intelligence` | `/launches`, `/smart-money`, `/consensus`, `/whales`, `/narratives`, `/social`, `/predictive`, `/rankings`, `/cross-chain`, `/adversarial` |
| `/api/v1/pumpfun` | `/status`, `/launches`, `/tokens/{mint}`, `/events` |

## Risk, research, execution, analytics

| Prefix | Representative paths |
|---|---|
| `/api/v1/rme` | `/status`, `/config`, `/exposure`, `/exits`, `/mode`, `/emergency`, `/signer`, `/authorizations` |
| `/api/v1/hre` | `/status`, `/coverage`, `/backtests`, `/paper`, `/shadow`, `POST /runs`, `POST /paper/validation` |
| `/api/v1/mle` | `/status`, `/readiness`, `/venues`, `/quote`, `/orders`, `/positions`, `/receipts`, `POST /execute` |
| `/api/v1/tae` | `/status`, `/portfolio`, `/performance`, `/costs`, `/attribution`, `/agents` |
| `/api/v1/aal` | `/status`, `/alerts`, `/health`, `/reports`, `/telegram`, `/audit/verify`, WS `/ws` |
| `/api/v1/deployment` | `/readiness`, `/status`, `/activate-live`, `/controls`, `/dlq`, `/rpc`, `/reconcile` |
| `/api/v1/security` | `/status`, `/mfa/enroll`, `/mfa/confirm`, `/vault`, `/secrets/rotate` |

Mutating routes require the matching RBAC permission. Owner-only actions include live activation, emergency controls, paper validation, and security vault operations.
