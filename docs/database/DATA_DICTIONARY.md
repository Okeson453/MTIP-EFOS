# Data dictionary

This dictionary covers the fields operators most often inspect. Column types follow the SQLAlchemy models.

## Honesty states

| Value | Meaning |
|---|---|
| `unavailable` | A required observation is missing |
| `unverified` | A check ran without conclusive evidence |
| `unconfigured` | An optional integration or capital value is unset |
| `incomplete` | History or payload coverage is partial |
| `blocked` | A gate refused the action or score |
| `insufficient_sample` | Metrics need more closed trades or observations |
| `paper` / `shadow` / `simulated` / `live` | Book labels that must not be mixed |

## Selected entities

| Table | Important fields |
|---|---|
| `tokens` | chain, address, decimals, mint/freeze authorities, price |
| `trading_pairs` | pair address, liquidity, volume |
| `token_intelligence_reports` | verdict `pass`/`reject`/`quarantine`, reasons, evidence |
| `wallet_performance` | realized PnL, win rate, profit factor, completeness, classification |
| `wallet_relationships` | source, target, type, strength `verified`/`probable`/`weak` |
| `opportunity_score_history` | score or null, status `unscored`/`scored`/`blocked` |
| `agent_decisions` | agent, decision, evidence, fallback or model source |
| `risk_authorizations` | issued, consumed, revoked, expired |
| `paper_trades` | side, quantity, fill price, fees, slippage, label `paper` |
| `paper_accounts` | cash, capital, realized PnL |
| `orders` | live order state; empty while live execution is blocked |
| `transaction_receipts` | on-chain confirmation; empty while live execution is blocked |
| `tae_snapshots` | book-separated portfolio and PnL |
| `audit_events` | actor, action, resource, `prev_hash`, `event_hash` |
| `deployment_state` | live readiness inputs and mode |
| `signing_key_refs` | public key metadata only; never raw private keys |

Missing numeric fields stay null. They are not coerced to zero unless a filled ledger actually computed zero.
