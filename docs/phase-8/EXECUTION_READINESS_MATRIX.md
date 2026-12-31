# Execution readiness matrix

Live execution is unauthorized on every chain. Capability flags are not treated as operational proof.

Probe evidence is from this environment on 2026-12-31 using the existing adapter factory and public RPC defaults.

| Chain | Ingestion | Intelligence | Security | Simulation | Execution |
|---|---|---|---|---|---|
| Solana | Persisted adapter health up. Tokens and pools written | Partial. Existing Solana intelligence remains primary | Partial. Mint metadata verified for wrapped SOL. Full MCIE cycle not re-run locally | Supported by existing Solana path. Live simulation not re-run here | Blocked. Paper mode. Primary network, still unauthorized |
| Ethereum | Persisted adapter health up. Tokens and pools written | Partial. Discovery and identity layer added. Wallet history missing | Partial. USDC metadata verified. GoPlus depends on provider | Flagged supported by existing EVM path. Not re-run live here | Blocked |
| BNB Smart Chain | Persisted adapter health up. Tokens and pools written | Partial | Partial. Fail-closed GoPlus path | Flagged supported. Not re-run live here | Blocked |
| Base | Persisted adapter health up. Tokens and pools written | Partial | Partial. Fail-closed GoPlus path | Flagged supported. Not re-run live here | Blocked |
| Arbitrum | Persisted adapter health up. Tokens and pools written | Partial | Partial. Fail-closed GoPlus path | Flagged supported. Not re-run live here | Blocked |
| Polygon | Persisted adapter health up. Tokens and pools written | Partial | Partial. Fail-closed GoPlus path | Flagged supported. Not re-run live here | Blocked |

## Gates

A chain cannot execute live transactions unless all of the following are true:

- adapter health is up
- security checks pass
- simulation or equivalent preflight is available
- RME authorization is issued
- `live_trading_enabled` is true
- Phase 8 readiness independently authorizes that chain

Phase 8 currently keeps `live_execution_authorized=false` for every chain, including Solana.
