# Chain security report

Security checks are family-specific.

## Solana

- Mint format validation
- On-chain mint metadata
- Mint authority
- Freeze authority
- Existing MCIE screening, RugCheck, and AdversarialDetector remain the Solana security path

EVM honeypot or proxy fields are not applied to Solana mints.

## EVM

- Contract format validation
- On-chain bytecode and ERC-20 metadata
- Existing GoPlus fail-closed screening for honeypot, sell restrictions, taxes, blacklist, mintability, hidden owner, and pausable transfers
- Missing GoPlus data quarantines the token

Solana mint and freeze assumptions are not applied to EVM contracts.

## Authorization

No chain adapter, Phase 8 API, or MAE fact can bypass AdversarialDetector, MEVGuardian, the Risk agent, or RME. Live execution remains unauthorized.

## Unverified areas

- Liquidity lock ownership on EVM is not independently verified by the Phase 8 facade
- Malicious approval pattern scanning is not implemented
- Concentrated holder risk depends on existing holder providers and stays unverified when those providers fail
