# Position management

## Implemented exits

- Initial stop-loss from `MTIP_INITIAL_STOP_LOSS_PCT` (default `-0.08`)
- Trailing activation from `MTIP_TRAILING_ACTIVATION_PCT` (default `0.15`)
- Trailing stop from `DEFAULT_TRAILING_STOP_PCT` (`0.08`) unless risk config overrides it
- Take-profit from `take_profit_pct` (default `0.20`) on paper and live position monitoring

Paper exits evaluate later observed prices. Live exit evaluation exists on the MLE path and is unproven because no live book exists.

## Take-profit

A distinct take-profit exit closes a position when the latest fresh observed price reaches entry times `1 + take_profit_pct`. Missing or stale prices do not trigger the exit.

## Limits

RME also enforces max position percent, max concurrent positions, liquidity, chain exposure, cluster exposure, strategy exposure, daily loss, and drawdown.

## Current maturity

Stop-loss, trailing-stop, and take-profit are implemented for paper and live position monitoring. Live position management remains unproven because no live book exists.
