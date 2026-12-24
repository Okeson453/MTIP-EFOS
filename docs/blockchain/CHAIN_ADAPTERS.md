# Chain adapters

Registry: `backend/src/mtip/chains/registry.py`.

| Slug | Family | Ingestion adapter | Execution |
|---|---|---|---|
| solana | Solana | `chains/solana/adapter.py` | Supported path, currently gated and blocked |
| ethereum | EVM | `chains/evm/adapter.py` | Supported path, currently gated and blocked |
| bnb | EVM | independent EVM adapter | Supported path, currently gated and blocked |
| base | EVM | independent EVM adapter | Supported path, currently gated and blocked |
| arbitrum | EVM | independent EVM adapter | Supported path, currently gated and blocked |
| polygon | EVM | independent EVM adapter | Supported path, currently gated and blocked |
| avalanche | EVM | independent EVM adapter | Supported path, currently gated and blocked |
| optimism | EVM | independent EVM adapter | Supported path, currently gated and blocked |
| sui | Move | `chains/nonevm/sui.py` | Reachability-only |
| aptos | Move | `chains/nonevm/aptos.py` | Reachability-only |
| ton | TON | `chains/nonevm/ton.py` | Reachability-only |
| tron | Tron | `chains/nonevm/tron.py` | Reachability-only |

Solana is the production-priority ingestion path. EVM execution adapters use chain-specific routers in `backend/src/mtip/mle/adapters/evm.py`. Reachability adapters live in `backend/src/mtip/mle/adapters/unsupported.py` and return `UNSUPPORTED_NOTE` rather than fabricating swaps.

`GET /api/v1/chains` and `GET /api/v1/chains/analytics` expose registered networks and ingested counts. `GET /api/v1/adapters/health` exposes probe results.
