# Daily performance engine

Daily net return is `(current equity - starting-of-day equity) / starting-of-day equity`.

The accounting cutoff is UTC midnight, matching the existing TAE and AAL windows. Realized and unrealized PnL remain separate. Daily realized return uses realized net PnL over starting-of-day equity.

Weekly and monthly realized PnL are summed from closed FIFO lots. Win rate, average trade duration, profit factor, and drawdown reuse `performance_from_lots`.

## Objective

The default daily objective is `2.50`, meaning a +250% aspiration. It is configurable. It is not a guaranteed or statistically established return.

The engine never forces trades to reach the objective, never increases risk because the objective is unmet, and never stops evaluating qualified opportunities because the objective was exceeded. Progress is reported from realized return. Unrealized gains are not displayed as realized profit.
