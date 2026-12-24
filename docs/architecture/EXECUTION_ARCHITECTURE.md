# Execution architecture

MLE prepares and, when gated, submits swaps. It never loads private keys. Signing happens only in the isolated signer.

## Adapters

- Solana: Jupiter quotes, venue probes, simulation, priority fees, blockhash freshness. `execution_supported=true`.
- EVM: independent adapters for Ethereum, BNB Chain, Base, Arbitrum, Polygon, Avalanche, and Optimism. `execution_supported=true`.
- Sui, Aptos, TON, Tron: reachability probes only. `execution_supported=false`. Quotes return `available=false`.

## Live gate

`backend/src/mtip/mle/gates.py` allows broadcast only when mode is `live`, live trading is enabled, the signer is enabled and ready, and emergency suspension is inactive. Any missing condition keeps broadcasting blocked.

Current verified reasons:

- `paper_mode_does_not_broadcast`
- `live_trading_disabled`
- `isolated_signer_disabled`
- `isolated_signer_not_ready`

## Persistence

Orders, receipts, `execution_attempts`, `execution_chain_status`, and `chain_nonces` persist with idempotent processing. Paper, simulated, and blocked attempts stay labelled and are never shown as live fills.

## Current status

Live signing, broadcasting, and on-chain execution are **blocked**. The latest acceptance snapshot recorded 0 live orders, 0 receipts, 0 signing attempts, and 0 signing key refs.
