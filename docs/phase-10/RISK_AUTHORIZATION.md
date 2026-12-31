# Independent risk authorization

RME remains an independent agent. Strategies, specialists, copy trading, tournament promotion, capital compounding, and MLE cannot authorize a trade.

## Issuance

RME issues an authorization only after deterministic pre-trade checks approve the proposal. The authorization binds proposal, chain, wallet, key reference, side, and maximum notional. MLE later binds the payload hash of the exact unsigned transaction.

## Checks that remain in force

Pre-trade evaluation still covers token screening, liquidity, position size, available capital, exposure, concentration, strategy authorization, slippage inputs, volatility, and execution readiness. During execution, unreliable market data and excess slippage reject the order.

## Emergency behavior

New buys are suspended. Protective sells may proceed only with reliable market data and a known exit size. The signer still validates the exit transaction. Scoped emergency fields can record chain, wallet, strategy, copy-trading, and new-entry scope. Global emergency sets those suspension flags.

## Non-override

- Copy-trading cycles return `copy_trading_suspended` during emergency suspension.
- Capital writes require `risk:override`.
- Live strategy promotion requires `risk:override` and the owner role.
- Signer validation fails closed when authorization is missing, expired, consumed, or mismatched.

Every assessment and authorization decision is persisted. Security alerts record emergency activation with operator, reason, and scope.
