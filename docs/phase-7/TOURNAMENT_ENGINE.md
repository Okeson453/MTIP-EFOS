# Phase 7 tournament engine

The tournament evaluates persisted strategies against the same paper-trade window, fee assumption, slippage limit, and execution constraint. Existing families are reused from the MSE catalog.

Short-the-hype and short-the-breakdown remain disabled unless the venue explicitly supports short exposure. Spot shorting is not assumed.

Ranking uses validated status first, then risk-adjusted return, then lower drawdown. Unrealized PnL is stored separately and is never counted as realized profit. Deposits, withdrawals, transfers, and airdrops are excluded from trading-performance calculations.

The existing MSE tournament continues to compute walk-forward follow-through. Phase 7 adds persisted leaderboard rows and equivalent-condition metadata.
