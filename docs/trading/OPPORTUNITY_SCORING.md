# Opportunity scoring

MSE scores a token only when required evidence is present. Implementation: `backend/src/mtip/mse/scoring.py`.

## Fail-closed inputs

A score stays null and status stays `blocked` when integrity is unreliable or MCIE verdict, price, liquidity, or 60-minute volume is missing. Artificial social verdicts and adversarial high-risk flags also block the score.

## Components and default weights

| Component | Weight | Notes |
|---|---|---|
| security | 0.30 | Present only after MCIE pass |
| liquidity | 0.20 | Scaled against 100000 USD |
| volume | 0.15 | Scaled against the configured minimum volume |
| holders | 0.10 | Included when top-10 concentration is known |
| momentum | 0.10 | Included when momentum is known |
| smart money | 0.10 | Included when a qualified wallet is present |
| cluster risk | 0.05 | Included when WIE reports cluster risk |
| HTIS quality | 0.05 | Included when HTIS quality is known |

The final score is the weighted mean of available components, clamped to `[0, 1]`. Optional Phase 5 components include social authenticity, lifecycle stage, wallet reliability, and exit feasibility when those observations exist. Scores are rankings, not probabilities of profit.

## Strategies and regimes

Families: `smart_money`, `independent`, `hybrid`, `chase_high`, `falling_knife`, `short_hype`, `short_breakdown`. Regimes: `bull`, `bear`, `sideways`, `high_volatility`, `low_liquidity`, `crash_stress`, `unknown`. MSE selects families from the current regime. Short families stay blocked on spot venues. Evaluation stays `insufficient_sample` until sample thresholds are met.

## Current maturity

Scoring is operational and fail-closed. The latest snapshot recorded 0 scored and 846 blocked opportunities because MCIE pass count was 0. Blocked opportunities cannot override RME.
