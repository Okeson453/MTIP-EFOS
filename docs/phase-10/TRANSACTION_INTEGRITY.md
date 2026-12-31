# Transaction integrity

The signer never signs an opaque serialized payload solely because its hash matches an authorization.

## Solana

The unsigned payload must decode as a legacy or v0 message. Checks:

- authorized wallet is a required signer
- authorized mint is present, unless the mint is wrapped SOL
- every program ID is allowlisted
- at least one Jupiter program instruction is present
- system transfers spend from the authorized wallet to the wallet or its wrapped-SOL or token associated account
- token transfers authorized by the wallet must send to the wallet or those associated accounts
- token approve instructions are rejected
- unknown programs and undecodable bytes are rejected
- v0 transactions that reference unresolved address-lookup accounts are rejected until those accounts can be resolved

Allowlisted programs are System, Token, Token-2022, Associated Token, Compute Budget, Memo, and the configured Jupiter program IDs.

## EVM

The unsigned payload must decode as EIP-1559. Checks:

- chain ID matches the authorized chain
- nonce is present and gas is within bounds
- approve destination is the proposal token, spender is the configured router, value is zero, and amount is positive and not unlimited
- wrap destination is the chain wrapped-native contract and value is positive
- swap destination is the configured router and selector is allowlisted
- swap calldata contains the proposal token or wrapped native
- swap recipient decodes to the authorized wallet, including the v2 selectors emitted by the execution builder

Preparatory approve and wrap signatures do not consume the authorization. The final swap signature does.

## Freshness and replay

Quotes older than `max_quote_age_seconds` are rejected by execution. Signer nonces and idempotency keys cannot be reused for a different payload. Authorization TTL is 300 seconds.

## Rejection

A failed intent check records a rejected signing attempt and a security alert. No signature is returned.
