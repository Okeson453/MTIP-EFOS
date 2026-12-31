# Cross-chain intelligence

## Token identity

A token identity is `chain + address`. Matching names or symbols create a `shared_symbol_correlation` with `identity_claimed=false`.

Identity may be claimed only when:

- the chain and address are the same, or
- verified wrapped-token evidence is supplied, or
- verified bridge evidence is supplied

Each relation stores source, confidence, and evidence. Existing CrossChainIntel links remain correlation records.

## Wallet intelligence

Wallets remain unique on `chain_id + address`. Cross-chain wallet relations are inferred unless ownership is independently verified.

The current implementation records same-address observations across chains as inferred. Infrastructure or exchange labels block any ownership claim. Shared exchange funding is not treated as common ownership.

SmartMoneyMapper and WalletReliability continue to operate on persisted chain-scoped wallets. Phase 8 does not merge wallet identities across networks.

## Opportunities

Opportunity records include chain, token, venue when known, evidence, confidence, liquidity, freshness, risk indicators, and expiry.

A displayed price difference is not a realizable arbitrage unless bridge cost, fees, liquidity, slippage, and settlement risk have been verified. The current engine records `realizable_arbitrage=false` and leaves execution cost unavailable when those checks are missing.

Opportunities do not authorize trades.
