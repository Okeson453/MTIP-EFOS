# PnL accounting

TAE computes analytics from persisted fills. Books: `live`, `paper`, `shadow`, `simulated`.

## Closed-lot PnL

```
gross = (exit_price_usd - entry_price_usd) * quantity
pnl_usd = gross - fees_usd
```

Lots are matched FIFO. Remaining buy fees stay with leftover inventory after a partial sell.

## Windows and ratios

TAE reports realized, unrealized, daily, weekly, monthly, and lifetime PnL when the sample exists. Win rate is wins divided by closed lots. Profit factor needs at least one losing trade. Drawdown uses capital when capital is configured. Empty samples stay `insufficient_sample`.

## Honesty

- Paper, shadow, and simulated figures are never live realized profit
- Missing live capital or verified live fills keep live PnL unavailable
- After remediation, paper account realized PnL and TAE paper realized PnL match

The latest snapshot: paper realized `-75.27341875`; live realized PnL unavailable with `insufficient_sample`.
