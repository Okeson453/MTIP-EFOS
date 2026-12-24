# Data ingestion

The ingestion worker (`python -m mtip.workers.ingestion`) polls configured providers and persists observations.

## Sources

- Chain RPC lists for Solana and seven EVM networks
- Reachability probes for Sui GraphQL, Aptos, TON, and Tron
- DexScreener, Jupiter, Pump.fun, Raydium, Orca, Meteora
- Optional keyed providers: Helius, QuickNode, Triton, Birdeye, Bitquery, GoldRush, Toncenter, TronGrid

## Bounds

Public RPC rate limits mean ingestion stores a bounded window of full transaction payloads. Defaults include `MTIP_INGESTION_TX_LIMIT=4` and `MTIP_INGESTION_WALLET_LIMIT=3`. Truncated payloads are stored as incomplete rather than inferred.

## Persistence and integrity

- Checkpoints: `ingestion_checkpoints`
- Adapter health: `adapter_health_snapshots`
- Status APIs: `/api/v1/ingestion/status`, `/api/v1/ingestion/checkpoints`, `/api/v1/integrity`

HTTP providers retry 429 and transient failures. Circuit breaking uses `MTIP_CIRCUIT_FAILURE_THRESHOLD` and `MTIP_CIRCUIT_RESET_SECONDS`. Missing provider values stay null.

## Current maturity

Ingestion is operational. Continuous polling means token, pair, and launch counts move over time. The final acceptance snapshot recorded 11946 tokens, 543 pairs, and 6052 launches.
