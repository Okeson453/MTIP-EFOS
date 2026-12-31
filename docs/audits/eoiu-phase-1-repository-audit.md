# EOIU Phase 1 — Repository audit, security, and infrastructure

Date: 2026-12-31  
Repository: [Okeson453/MTIP-EFOS](https://github.com/Okeson453/MTIP-EFOS)  
Active branch at audit: `main` (`b1b6ad5`)  
Constraint: paper mode remains the default. Live signing and broadcast stay fail-closed. Missing prices, fills, PnL, and chain records are not fabricated.

This audit inspected source, migrations, workers, APIs, tests, and Compose files. README and earlier reports were used only as pointers.

## Repository discovery

| Item | Finding |
|---|---|
| Authoritative repository | `Okeson453/MTIP-EFOS` (this workspace). Older docs still mention `Okeson453/mtip-trading-intelligence-platform`. |
| Default / active branch | `main` |
| Other branches | Historical `cursor/phase13-*`, `cursor/phase15-*`, and Dependabot branches. No separate EOIU development branch existed. |
| Runtime | FastAPI modular monolith, Next.js terminal, TimescaleDB, Redis, Redpanda, 13 worker processes including the isolated signer |
| Schema head at audit | Alembic `0016_performance_indexes` |

## Architecture inventory

MTIP remains one integrated platform:

- Six MAE agents: Scout, Filter, Analyst, Risk, Executor, Logger (`backend/src/mtip/mae/`)
- Engines: MCIE, HTIS, WIE, MSE, RME, HRE, MLE, TAE, AAL
- Solana ingestion and execution adapter
- Seven EVM execution adapters: Ethereum, BNB, Base, Arbitrum, Polygon, Avalanche, Optimism
- Sui, Aptos, TON, and Tron remain reachability-only
- Isolated signer process; API and agents never load private keys
- Paper, live, shadow, and simulated books stay separately labelled

Decision Checker is **MISSING**. MAE ends at Logger. Deterministic challenge after agents is RME plus MAE machine gates.

The fifteen EOIU specialist names (LaunchHunter, SmartMoneyMapper, WhaleTracker, and the rest) do **not** exist as modules. Overlap lives in MCIE, HTIS, WIE, MSE, and ingestion. Later phases must extend those engines rather than add a second agent ecosystem.

## Existing-agent assessment

| Agent | Implemented | Can sign / hold keys / bypass MCIE or RME |
|---|---|---|
| Scout | Yes, classifier + deterministic fallback | No |
| Filter | Yes, applies MCIE verdicts | No |
| Analyst | Yes, interprets opportunity scores | No |
| Risk | Yes, recommends posture only | No |
| Executor | Yes, proposes trades | No |
| Logger | Yes, records handoff | No |

Without `MTIP_XAI_API_KEY`, runtime is `degraded_no_xai_key`. Fallback suspends new proposals.

## Phase 1 capability findings

Status values are exactly EXISTS, NEEDS UPGRADE, MISSING, or BLOCKED.

| Component | Status | Location | Deficiency |
|---|---|---|---|
| Signer payload binding | NEEDS UPGRADE | `rme/persist.py`, `signer/engine.py`, `mle/adapters/evm.py` | Payload hash could be overwritten; preparatory detection used substring match; WETH withdraw skipped consume |
| Key / address correspondence | NEEDS UPGRADE | `signer/primitives.py`, `signer/engine.py`, `workers/signer.py` | 64-byte Solana secrets skipped public-key suffix check; no runtime `signing_key_refs` registrar; EVM MLE used a single `evm-trading` key id |
| Production secrets | NEEDS UPGRADE | `config.py`, `docker-compose.prod.yml`, `.env.production.example` | `CHANGE_ME*` values could boot production; prod Compose defaulted to development secrets |
| API / WebSocket auth | NEEDS UPGRADE | `api/middleware.py`, `security/tokens.py`, `api/routes/auth.py` | JWT without `jti` skipped revocation; API-key minting was not owner-only; sign/execute lacked step-up |
| Atomic reservations | NEEDS UPGRADE | `rme/reservations.py`, `rme/checks.py`, `hre/paper.py` | 300s TTL could free capital while a proposal or order was still in flight; no remaining-capital invariant; paper path did not lock the risk book |
| Duplicate-order protection | NEEDS UPGRADE | `mle/engine.py` | Pending orders with a transaction hash could be retried |
| Realized PnL / drawdown | NEEDS UPGRADE | `rme/exposure.py`, `tae/engine.py` | Drawdown used UTC-day realized PnL; live fill price could be derived from requested notional; TAE ignored FIFO skipped fills |
| `$20` experiment book | MISSING | config / RME | No `$12` deployable / `$8` reserve profile |
| Emergency shutdown | NEEDS UPGRADE | `rme/engine.py` | Emergency trigger did not take the risk-book lock |
| Live signing / broadcast | BLOCKED | gates, signer defaults | Remains fail-closed until owner activation, MFA, signer, and keys are present |
| Dependency advisories | EXISTS | previous remediation | Rechecked during this phase |

## Prioritized remediation backlog

1. Bind authorization payloads once per in-flight step; refuse overwrite after consume.
2. Detect preparatory EVM calls from decoded calldata selectors only; consume on value-moving calls.
3. Reject production `CHANGE_ME` secrets and remove development defaults from production Compose.
4. Require JWT `jti`; owner-only API keys; step-up on sign and execute.
5. Hold reservations while proposals or orders remain in flight; enforce remaining capital and the optional `$20/$12/$8` experiment book.
6. Reconstruct drawdown from lifetime realized PnL; refuse derived live fill prices; fail closed when FIFO skips fills.
7. Register public signer key refs from loaded keys; verify 64-byte Solana key correspondence.
8. Lock the risk book during emergency suspension.

Live execution stays unauthorized until these controls remain in place and the existing live-readiness gate passes.
