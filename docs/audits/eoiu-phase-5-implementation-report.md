# EOIU Phase 5 — Opportunity scoring and cross-chain intelligence

Status: COMPLETED  
Date: 2026-12-31

## Changes implemented

OpportunityRanker and CrossChainIntel extend the existing fail-closed MSE scorer.

- Security remains an independent eligibility gate. MCIE must pass before a score is produced.
- Scores now include social authenticity, lifecycle, wallet reliability, and exit feasibility when those observations exist.
- Weights are configurable. Scores are rankings, not probabilities of profit.
- Ranked rows persist score, evidence, timestamp, confidence, and rejection reasons.
- EVM tokens can receive a GoPlus security verdict. Missing GoPlus data stays quarantine, never pass.
- Cross-chain links use shared symbols only and do not claim identity.
- The opportunity board shows persisted rankings and cross-chain links, including empty and rejection states.

## Acceptance

Every ranked opportunity has an explainable score or explicit rejection reasons, source evidence, and a timestamp.

## Verification

- Targeted tests: `test_eoiu_phase5.py` and `test_mse.py` passed
- Alembic head after Phase 5: `0021_eoiu_phase5_ranking`
