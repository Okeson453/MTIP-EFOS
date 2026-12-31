# EOIU Phases 6–10 re-verification

Date: 2026-12-31  
Baseline: `main` at `cfb03d5`

This re-verification inspected current source against the EOIU directive and the unresolved review findings on the merged Phase 6–10 pull requests.

## Findings fixed

| Phase | Finding | Fix |
|---|---|---|
| 6 | Priority fees were observed but never capped, and a missing Solana fee was treated as zero | Reject unverified or above-cap priority fees before signing |
| 7 | Paper and backtest evaluation hardcoded a favorable regime for adaptive families | Evaluate adaptive families against the persisted market regime |
| 7 | Strategy-specific position caps were stored but not applied | Cap paper and RME size by `strategy_max_position_pct` |
| 8 | Observed volatility never reached pre-trade sizing | Pass observed bar or performance volatility into RME and paper contexts |
| 8 | Paper correlation stayed unverified, so a second paper entry could never open after correlation was checked | Verify paper correlation from deployer and cluster evidence |
| 8 | Whale distribution exits used any historical event | Scope distribution signals to the open position |
| 8 | A partial-exit decision counted as a completed sale before the fill | Treat a partial exit as complete only after the allocation is marked partial |
| 9 | Paper eligibility also selected the exit family for open positions | Keep eligibility on new entries and exit with the position's own strategy |
| 9 | Tournament samples included watch signals | Score buy signals only |
| 9 | Live promotion authorization was not preserved or enforced | Preserve authorization while the strategy stays paper-eligible, and require it for live pre-trade approval |
| 9 | Parameter optimization recorded no observed result | Persist a research-only hit-rate suggestion without writing risk limits |
| 10 | Filter could pass when no adversarial assessment existed | Quarantine missing adversarial assessments |

## Remaining limits

- Current Solana and EVM adapters remain spot venues, so short strategies stay blocked.
- EVM quotes still do not expose observed price impact. Execution continues to enforce the configured slippage bound and does not invent impact.
- Live signing and broadcast remain fail-closed.
- Tournament promotion still requires a sufficient out-of-sample sample. Insufficient samples stay in research.
