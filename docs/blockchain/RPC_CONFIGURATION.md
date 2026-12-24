# RPC configuration

RPC endpoints are comma-separated failover lists. Settings helpers deduplicate URLs and prefer configured paid endpoints.

## Solana order

1. `MTIP_HELIUS_RPC_URL`, or a Helius URL built from `MTIP_HELIUS_API_KEY`
2. `MTIP_QUICKNODE_SOLANA_URL`
3. `MTIP_TRITON_SOLANA_URL`
4. `MTIP_SOLANA_RPC_URLS`

## EVM

Each network has its own list: `MTIP_ETHEREUM_RPC_URLS`, `MTIP_BNB_RPC_URLS`, `MTIP_BASE_RPC_URLS`, `MTIP_ARBITRUM_RPC_URLS`, `MTIP_POLYGON_RPC_URLS`, `MTIP_AVALANCHE_RPC_URLS`, `MTIP_OPTIMISM_RPC_URLS`. Ethereum can prepend `MTIP_QUICKNODE_ETHEREUM_URL`.

## Non-EVM reachability

- `MTIP_SUI_GRAPHQL_URL`
- `MTIP_APTOS_RPC_URL`
- `MTIP_TON_RPC_URL`
- `MTIP_TRON_RPC_URL`

## Operations

`GET /api/v1/deployment/rpc` reports failover status. Public endpoints work without keys and are rate-limited. Optional paid endpoints increase historical coverage when configured. A failed probe stays failed. It does not invent chain state.
