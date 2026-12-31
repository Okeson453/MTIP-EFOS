# Multi-chain architecture

Phase 8 sits beside the existing chain adapters, ingestion pipeline, specialist coordinator, MCIE, RME, and MLE. It does not create a second execution stack.

## Layers

1. Existing adapters remain the chain I/O boundary.
2. `UnifiedChainAdapter` exposes a provider-independent facade and reports unsupported methods instead of inventing results.
3. `MultichainEngine` probes adapters, discovers tokens, persists normalized events, identity relations, wallet relations, opportunities, provider health, and readiness.
4. MAE reads persisted Phase 8 facts. Scout, Filter, Analyst, Risk, Executor, and Logger stay in place.
5. RME remains the only trade authorizer. Phase 8 facts set `phase8_authorizes_trade=false`.

## Event contract

Every normalized event retains:

- chain ID
- network
- transaction hash or signature
- block number or slot
- event timestamp
- wallet address when known
- token identifier when known
- provider provenance
- confirmation or finality status
- chain-specific payload

Idempotency uses `network:tx_id:event_index`.

## Failure handling

- Adapter or DexScreener failures mark provider health down.
- Failed providers write a dead-letter record.
- Opportunity generation skips chains whose latest probe is not `up`.
- A block or slot regression is recorded as `reorg_suspected` and is not treated as final.

## Compatibility

Solana ingestion, Pump.fun intelligence, paper trading, and MAE handoff remain unchanged. Existing `/api/v1/chains` routes stay in place. Phase 8 adds `/api/v1/multichain/*`.
