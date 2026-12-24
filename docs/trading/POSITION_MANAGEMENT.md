# Position management

## Implemented exits

- Initial stop-loss from `MTIP_INITIAL_STOP_LOSS_PCT` (default `-0.08`)
- Trailing activation from `MTIP_TRAILING_ACTIVATION_PCT` (default `0.15`)
- Trailing stop from `DEFAULT_TRAILING_STOP_PCT` (`0.08`) unless risk config overrides it

Paper exits evaluate later observed prices. Live exit evaluation exists on the MLE path and is unproven because no live book exists.

## Not implemented

A distinct take-profit exit is not implemented. There is no `take_profit` path in the backend. Trailing-profit protection is the implemented profit-taking control.

## Limits

RME also enforces max position percent, max concurrent positions, liquidity, chain exposure, cluster exposure, strategy exposure, daily loss, and drawdown.

## Current maturity

The latest acceptance audit marked automated position management **PARTIAL**: stop-loss and trailing-stop work on paper, take-profit is absent, and live position management has not been observed.
