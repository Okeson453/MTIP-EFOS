# Phase 10 threat model

## Assets

- Trading wallet authority held only by the isolated signer
- RME authorization records and capital reservations
- Session tokens, API keys, and the signer internal token
- Portfolio cash, positions, and transaction state
- Market and execution event streams

## Trust boundaries

1. Browser to API. The browser is untrusted. It may hold a session token in `sessionStorage`, and it must not hold private keys.
2. API and workers to the isolated signer. Only the signer process loads key material.
3. RME to MLE. MLE may execute only an issued RME authorization.
4. MLE to chain RPC. RPC responses are untrusted until confirmation.
5. Compose network to Redis, PostgreSQL, and Kafka. Production Redis requires a password. Development networks are assumed local.

## Threats and controls

| Threat | Control |
|---|---|
| Stolen browser token used to sign | API cannot sign. Signer requires the internal token, an RME authorization, and a bound payload. |
| Arbitrary serialized transaction presented for signature | Signer decodes and allowlists instructions before signing. |
| Approve to an attacker spender | EVM approve must target the proposal token and the configured router, with a finite amount. |
| Authorization reused or rebound to a new swap | Swap signing consumes the authorization. Rebind after a swap hash is rejected. |
| Replay of a signed request | Idempotency key and nonce uniqueness. |
| Duplicate submission after an uncertain broadcast | Order is marked uncertain and is not resubmitted automatically. |
| Strategy, copy, or specialist module bypasses Risk | Authorization is issued only by RME. Signer rejects missing or mismatched authorization. |
| Emergency stop leaves new entries open | Emergency suspension blocks buys, scoped chains, wallets, strategies, and copy-trading proposals. |
| Emergency stop abandons positions | Hold policy continues monitoring. Flatten policy authorizes protective exits without silently dropping the position. |
| Secret written to logs | Structured logs redact secret-bearing keys. |
| Cross-site cookie mutation | Cookie-only writes check Origin against the CORS allowlist. HttpOnly cookie is set by the API. |

## Out of scope for a completed claim

- Private mempool or builder submission
- Kafka SASL
- Hardware security module custody
- Guaranteed prevention of sandwich attacks

These remain documented limitations. They are not treated as resolved by configuration alone.
