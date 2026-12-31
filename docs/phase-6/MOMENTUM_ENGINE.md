# Phase 6 momentum intelligence engine

The Phase 6 engine reuses Phase 5 timeframe, pressure, whale, liquidity, and exit-capacity helpers. It does not invent candles for unsupported intervals.

## Inputs

Persisted token-performance bars, Pump.fun trades, whale events, holder snapshots, wallet performance, adversarial assessments, executable sell quotes, and Phase 5 continuation assessments.

## Score

The Momentum Intelligence Score records:

- score and confidence
- positive and negative indicators
- missing-data and staleness penalties
- data freshness
- prediction horizon `next_persisted_bar`
- model version `phase6.momentum.v1`

A rising displayed price is not treated as a guaranteed continuation. Missing or stale inputs reduce confidence.

## Additional measurements

When the underlying observation exists, the engine also records trade frequency, volume acceleration, market-cap change, holder growth and concentration, smart-money participation, volume-to-liquidity ratio, momentum divergence, volatility expansion or contraction, and executable exit capacity.

USD-normalized Pump.fun trade volume stays unavailable because those trades are stored in native lamports.
