# Phase 6 token lifecycle prediction

Phase 6 classifies tokens into:

1. `PRE_LAUNCH`
2. `EARLY_LAUNCH`
3. `EARLY_GROWTH`
4. `ACCELERATION`
5. `MATURITY`
6. `DISTRIBUTION`
7. `DECLINE`
8. `TERMINAL`

Classification uses trades, bars, age, holder growth, liquidity change, volume and price acceleration, selling pressure, whale distribution, and exit capacity. The engine does not assume every token follows the same sequence. Skipped or reversed transitions are recorded when the observed stage change jumps or moves backward.

Each prediction stores transition probability, expected next stage, confidence, supporting observations, time spent in the current stage, and model version `phase6.lifecycle.v1`. Transition probabilities are evidence scores, not guaranteed outcomes.

Historical transitions are persisted in `lifecycle_prediction_transitions` and exposed on the lifecycle endpoint and predictive dashboard.
