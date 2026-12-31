# EOIU capability gap matrix

Date: 2026-12-31  
Baseline: `main` at `b1b6ad5`, inspected from source.

Each capability is classified with exactly one status: EXISTS, NEEDS UPGRADE, MISSING, or BLOCKED.

## Existing MTIP engines

| Component | Status | Location | Existing functionality | Required change |
|---|---|---|---|---|
| MCIE | NEEDS UPGRADE | `backend/src/mtip/mcie/` | Solana discovery, launch monitoring, fail-closed security | Extend with LaunchHunter and WhaleTracker; EVM screening remains unimplemented |
| HTIS | NEEDS UPGRADE | `backend/src/mtip/htis/` | Solana reconstruction, realized rankings, smart-money labels | Coverage and completeness limit qualification; EVM history is blocked |
| WIE | NEEDS UPGRADE | `backend/src/mtip/wie/` | Clusters, funding paths, relationship graph, identity attribution false | No independence certificate; MSE insider cluster query did not match WIE cluster types |
| MSE | NEEDS UPGRADE | `backend/src/mtip/mse/` | Three strategies, regime, fail-closed scores | Smart-money follow uses the first viable wallet, not independent consensus |
| MAE | EXISTS | `backend/src/mtip/mae/` | Six-agent handoff and fallback | Decision Checker remains missing; live Grok is unconfigured |
| RME | NEEDS UPGRADE | `backend/src/mtip/rme/` | Deterministic limits, authorizations, reservations, emergency mode | Remaining-capital, reservation TTL, drawdown window, experiment book |
| HRE | NEEDS UPGRADE | `backend/src/mtip/hre/` | Replay, backtests, paper, shadow | Paper allocator bypassed reservations and the risk-book lock |
| MLE | NEEDS UPGRADE | `backend/src/mtip/mle/` | Quotes, simulation, gated execution | Pending retry, unverified live fills, EVM key id |
| TAE | NEEDS UPGRADE | `backend/src/mtip/tae/` | Separate live/paper/shadow/simulated books | FIFO skipped fills still produced a numeric realized figure |
| AAL | EXISTS | `backend/src/mtip/aal/` | Alerts, audit verify, monitoring | Telegram stays unconfigured until credentials exist |
| Isolated signer | NEEDS UPGRADE | `backend/src/mtip/signer/` | Fail-closed signing, payload rehash, key correspondence | Binding, preparatory detection, key registrar |
| Solana adapter | EXISTS | `chains/solana`, `mle/adapters/solana.py` | Discovery, history, quotes, gated execution | Live broadcast remains blocked |
| Seven EVM adapters | NEEDS UPGRADE | `chains/evm`, `mle/adapters/evm.py` | Independent routers and fees | Wallet history and MCIE screening are not operational |
| Sui / Aptos / TON / Tron | BLOCKED | `chains/nonevm`, `mle/adapters/unsupported.py` | Reachability only | Quotes and swaps are not implemented |

## Fifteen specialist capabilities

| Capability | Status | Overlap | Gap |
|---|---|---|---|
| LaunchHunter | NEEDS UPGRADE | Ingestion + MCIE launches | No dedicated age-ranked hunt; launch rows were insert-only; Raydium list was not newest-first |
| SmartMoneyMapper | NEEDS UPGRADE | HTIS + WIE + MSE | No independence verification or cluster profitability map |
| WhaleTracker | MISSING | MCIE holder snapshot | No holder history, accumulation, or distribution events |
| NarrativeHunter | NEEDS UPGRADE | MCIE keyword tags | No social feeds; Phase 3 |
| SocialAuthenticity | MISSING | none | Phase 3 |
| EarlyMomentum | NEEDS UPGRADE | MSE indicators | Not probability-calibrated; Phase 4 |
| TokenLifecycle | MISSING | MCIE pair age heuristic | Phase 4 |
| WalletReliability | NEEDS UPGRADE | HTIS metrics | No regime or deterioration model; Phase 4 |
| CrossChainIntel | MISSING | Solana-first intelligence | Phase 5 |
| OpportunityRanker | NEEDS UPGRADE | MSE `score_opportunity` | Scores are explainable but not EOIU-complete; Phase 5 |
| MEVGuardian | NEEDS UPGRADE | MLE simulation and slippage | Phase 6 |
| ExitOptimizer | NEEDS UPGRADE | RME stops / trailing | Take-profit is not implemented; Phase 8 |
| AdversarialDetector | NEEDS UPGRADE | MCIE wash/sniper heuristics | Phase 6 |
| StrategyTournament | NEEDS UPGRADE | HRE backtests, MSE comparison | Phase 9 |
| CapitalEfficiency | NEEDS UPGRADE | RME sizing | Phase 8; Phase 1 adds remaining-capital and experiment reserve |

## Phase 2 acceptance map

| Requirement | Pre-implementation status |
|---|---|
| Real-time token and pool discovery | NEEDS UPGRADE |
| Historical wallet reconstruction | EXISTS on Solana, coverage-limited |
| Profitable wallet identification | EXISTS, fail-closed |
| Wallet cluster relationship graphs | EXISTS |
| Common funding-source analysis | EXISTS |
| Independent wallet verification | MISSING |
| Accumulation and distribution detection | MISSING as holder-flow; MSE price/volume labels are a different signal |
| Insider and sniper identification | NEEDS UPGRADE |
| Wallet consensus of 3+ independent profitable wallets | MISSING |
| Consensus triggers investigation, not an automatic trade | MISSING |

Phase 2 implements LaunchHunter, SmartMoneyMapper, and WhaleTracker as deterministic extensions of MCIE, HTIS, and WIE. It does not create a second execution pipeline.
