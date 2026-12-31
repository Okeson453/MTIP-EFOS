# Position management

## Implemented exits

- Initial stop-loss from `MTIP_INITIAL_STOP_LOSS_PCT` (default `-0.08`)
- Trailing activation from `MTIP_TRAILING_ACTIVATION_PCT` (default `0.15`)
- Trailing stop from `DEFAULT_TRAILING_STOP_PCT` (`0.08`) unless risk config overrides it

Paper exits evaluate later observed prices. Live exit evaluation exists on the MLE path and is unproven because no live book exists.

## Not implemented

ExitOptimizer can take a partial profit when the observed gain reaches 20 percent, and it can exit on trailing stops, stop-loss, liquidity deterioration, or an observed whale distribution. Missing prices stay unverified. Trailing-profit protection remains in place.

## Limits

RME also enforces max position percent, max concurrent positions, liquidity, chain exposure, cluster exposure, strategy exposure, daily loss, and drawdown.

## Current maturity

The latest acceptance audit marked automated position management **PARTIAL**: stop-loss and trailing-stop work on paper, take-profit is absent, and live position management has not been observed.
