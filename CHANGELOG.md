# Changelog

All notable changes to MTIP are recorded here. The format follows [Keep a Changelog](https://keepachangelog.com/). Versioning follows the platform version in `backend/pyproject.toml`.

## [Unreleased]

### Added

- Phase 0 repository audit, capability matrix, security report, performance report, and implementation plan for the trading-intelligence upgrade
- Phase 1 Pump.fun intelligence: on-chain create/buy/sell decoding, bonding-curve monitoring, creator evidence, graduation and PumpSwap verification, APIs, and dashboard views
- Phase 2 specialist intelligence: versioned contracts, coordinated worker, 7-day wallet windows, MAE fact routing, and fail-closed ranking penalties
- Phase 3 copy trading: established and emerging wallet qualification, Pump.fun activity monitoring, direct/intelligent/consensus modes, and paper-only follower attribution
- Phase 4 adaptive profit capture: executable-quote net PnL, partial exits, volatility-adjusted trailing protection, and capital recycling after confirmed exits
- Phase 5 momentum continuation: multi-timeframe evidence, buying and selling pressure, whale independence, executable exit capacity, and hold/exit recommendations that do not authorize trades
- Phase 6 predictive momentum and lifecycle intelligence: explainable scores, eight-stage lifecycle prediction, calibrated outcome review, MAE fact routing, and fail-closed position recommendations
- Phase 7 strategy tournament: versioned registry, equivalent-condition evaluation, bounded optimization records, fail-closed promotion, and allocation recommendations that cannot authorize trades
- EOIU Phase 1 repository audit, capability gap matrix, and security/accounting remediation
- EOIU Phase 2 LaunchHunter, SmartMoneyMapper, and WhaleTracker as deterministic extensions of MCIE, HTIS, and WIE
- EOIU Phase 3 NarrativeHunter and SocialAuthenticity with fail-closed social evidence
- EOIU Phase 4 EarlyMomentum, TokenLifecycle, and WalletReliability with walk-forward validation
- EOIU Phase 5 OpportunityRanker and CrossChainIntel with fail-closed security gates
- EOIU Phase 6 AdversarialDetector and MEVGuardian with pre-sign rejection
- EOIU Phase 7 adaptive MSE strategy selection with spot-venue short blocking
- EOIU Phase 8 ExitOptimizer and CapitalEfficiency with auditable allocations
- EOIU Phase 9 StrategyTournament with paper promotion and degradation suspension
- EOIU Phase 10 MAE fact integration and independent Decision Checker

## [1.0.0] - 2026-12-24

Phase 15 live autonomous trading deployment. Paper mode remains the safe default. Live signing and broadcasting stay fail-closed.

### Added

- Phase 1: core schema, RBAC, audit trail, FastAPI service, and Compose stack
- Phase 2: blockchain ingestion and multi-chain adapters
- Phase 3: MCIE token security intelligence
- Phase 4: HTIS historical wallet reconstruction
- Phase 5: WIE wallet clustering and relationship graphs
- Phase 6: MSE quantitative strategies and fail-closed opportunity scoring
- Phase 7: MAE six-agent orchestration with Grok integration and deterministic fallback
- Phase 8: RME independent risk authorization and isolated signing
- Phase 9: HRE historical replay, backtesting, paper trading, and shadow portfolio
- Phase 10: MLE multi-chain execution adapters and gated broadcast
- Phase 11: TAE fail-closed live, paper, shadow, and simulated analytics
- Phase 12: AAL alerts, reports, monitoring, and SHA-256 audit verification
- Phase 13: complete operator terminal
- Phase 14: end-to-end paper-trading validation and restart persistence
- Phase 15: MFA, vault, live-readiness gate, production Compose, DLQ, and reconciliation

### Audits

- Phase 1–5, 6–10, 11–15, and Phase 14 verification reports under `docs/verification/`
- Final 20-criteria acceptance audit: `docs/verification/final-platform-acceptance-report.md`
- Final acceptance decision: **NOT YET ACCEPTED — BLOCKED / PARTIAL**

### Fixed

- Paper realized PnL, cash, and TAE now reconcile from the full fee-inclusive filled ledger

### Known limitations

- Live Grok calls require `MTIP_XAI_API_KEY`
- Historical backtests currently produce 0 closed simulated trades because point-in-time MCIE evidence is missing
- Live signing, broadcasting, and on-chain execution are blocked without a funded isolated wallet
- Distinct take-profit exits are not implemented; stop-loss and trailing-profit protection are implemented
- Sui, Aptos, TON, and Tron adapters are reachability-only
