# Phase 8 acceptance test report

Phase 8 is not marked complete.

## Verified in this environment

- Existing adapter factory still builds independent Solana and EVM adapters
- Live health probes succeeded for Solana, Ethereum, BNB, Base, Arbitrum, and Polygon
- Solana wrapped SOL metadata and Ethereum USDC metadata were read from chain state
- Alembic upgraded through `0034_phase8_multichain` on local TimescaleDB
- A live Phase 8 engine cycle persisted provider health, normalized events, tokens, pools, identity correlations, opportunities, and readiness for all six chains
- A second cycle reused identity relations and did not claim identity from shared symbols
- APIs returned persisted readiness, Ethereum USDC metadata, Solana security results, and `wallet_history_unsupported` for EVM wallet history
- Browser verification of `/market/multichain` showed six-chain readiness, persisted events, symbol-only identity rows with identity claimed no, and opportunities with realizable arbitrage no
- Unit tests cover token validation, symbol-only identity rejection, infrastructure wallet funding, family-specific security, non-executable price divergence, event normalization, provider failure, reorg detection, finality, and unauthorized execution
- Local full pytest after Kafka was available: 325 passed, 4 skipped, 1 failed. The failure was `test_state_survives_api_and_worker_restart`, which attempted `docker compose restart` while the Compose stack was not running
- MAE decision checker challenges Phase 8 trade or live-execution authorization

## Not verified here

- Full GitHub CI on this Phase 8 branch
- EVM wallet history, transfer logs, and swap logs
- Cross-chain wallet relations, because no multi-chain wallets were persisted
- Realizable cross-chain arbitrage
- Live execution on any chain
- Live reorg replay against a forked chain

## Acceptance mapping

| Requirement | Result |
|---|---|
| Existing Solana functionality remains | Preserved. Phase 8 adds a layer and does not replace Solana ingestion or MAE |
| Each newly supported chain has a verified adapter | Adapter health and latest block verified live. Full operational support is not claimed |
| Real chain data is ingested | Live cycle persisted tokens and pools for all six chains |
| Events normalized without losing chain-specific evidence | Persisted events retained slot or block fields and provider provenance |
| Duplicate events handled idempotently | Unique idempotency key implemented and reused across cycles |
| Token identity relationships are evidence-based | Persisted relations were shared-symbol correlations with identity claimed false |
| Cross-chain wallet intelligence | Rules implemented. No wallet relations were persisted in this environment |
| Opportunity ranking is explainable | Persisted records include confidence, freshness, and risk indicators |
| Chain-specific security checks | Solana wrapped SOL returned a Solana-family pass. EVM wallet and GoPlus paths remain chain-specific |
| Provider outages and rate limits | Failures do not create market intelligence |
| Reorg and finality | Detection helpers unit tested. Live reorg replay was not available |
| Execution readiness assessed per chain | All six chains persisted ingestion verified and execution blocked |
| No unauthorized chain can execute live transactions | Live flags remained false |
| MAE integration | Persisted facts and decision-checker challenges added |
| APIs and frontend display actual data | Browser pages rendered persisted Phase 8 records |
| Unit, integration, security, and regression tests | Local tests ran. Branch CI is still required |

## Honesty

Interfaces, schemas, and configuration were not treated as completion. Missing EVM wallet history and blocked live execution remain documented as missing or blocked. Phase 8 is not marked complete.
