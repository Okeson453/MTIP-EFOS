# Chain adapter specification

The existing `ChainAdapter` protocol remains the low-level contract: ping, latest block, transaction, token metadata, native balance, and health.

Phase 8 adds `UnifiedChainAdapter` for the six initial chains.

## Supported facade methods

| Method | Solana | EVM Phase 8 chains |
|---|---|---|
| Chain metadata | Existing adapter family and confirmation requirement | Existing numeric chain ID and confirmation requirement |
| Native asset | SOL | ETH, BNB, or POL from factory metadata |
| Token validation | Mint format plus `getAccountInfo` mint parse | ERC-20 format plus `eth_getCode` and metadata calls |
| Wallet activity | `getSignaturesForAddress` | Unsupported. Returns `wallet_history_unsupported` |
| Transaction lookup | Existing `getTransaction` | Existing `eth_getTransactionByHash` and receipt |
| Network and provider health | Existing adapter health | Existing adapter health with chain-id check |
| DEX discovery | DexScreener profiles and pairs | DexScreener profiles and pairs |
| Holder information | Existing MCIE and GoPlus Solana paths | Existing GoPlus EVM screening |

Unsupported work is reported as unavailable. The facade does not synthesize logs, holders, or wallet history.

## Independence

Each EVM chain keeps its own adapter instance, RPC list, numeric chain ID, and DexScreener chain ID. BNB uses DexScreener `bsc`. Signing assumptions are not shared across families.
