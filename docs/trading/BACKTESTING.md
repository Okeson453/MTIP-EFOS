# Backtesting

HRE backtests persisted history. It never writes synthetic candles as market data.

## Kinds

`strategy`, `wallet_follow`, `walk_forward`, `monte_carlo`, `regime`.

## Simulation rules

- Fee: 30 bps
- Delay: 15 seconds
- Research capital: 10000 USD
- Liquidity cap: 2% of observed liquidity
- Walk-forward folds: 4
- Monte Carlo: 200 paths, minimum 10 closed simulated trades
- Replay minimum events: 6

Point-in-time queries hide later observations. Tokens that later went dark remain eligible.

## APIs

`GET /api/v1/hre/coverage`, `/replays`, `/backtests`, `/backtests/{id}`, and `POST /api/v1/hre/runs`.

## Current maturity

The engine is implemented. The latest acceptance audit marked realistic historical backtesting **PARTIAL**: coverage was sufficient, 14 backtests were stored, and closed simulated trades were 0 because point-in-time MCIE evidence was missing. Metrics that need a closed-trade sample stay `insufficient_sample`. Simulated results are never live realized profit.
