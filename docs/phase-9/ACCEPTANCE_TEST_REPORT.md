# Phase 9 acceptance test report

Phase 9 is not marked complete.

## Unit coverage

`backend/tests/test_phase9_capital.py` checks:

- deposits, transfers, and airdrops are not trading profit
- daily return uses starting-of-day equity
- compounding uses realized PnL only and ignores unrealized gains
- unresolved reservations block compounding release
- the +250% objective does not force trades or treat unrealized return as realized
- reservations cannot overspend available capital
- allocation fails closed without liquidity evidence and never authorizes a trade
- the MAE decision checker challenges Phase 9 trade authorization

## Local persistence evidence

- Alembic upgraded `0034_phase8_multichain` to `0035_phase9_capital`
- A Phase 9 cycle with `MTIP_PAPER_CAPITAL_USD=1000` persisted starting capital `1000`, current equity `1050` after a `$50` deposit, realized PnL `0`, and daily return `0`
- The deposit was stored with `trading_profit=false`
- Reservation `r1` for `100` succeeded, a second reservation for `10000` was refused, and a duplicate `r1` request was idempotent
- `GET /api/v1/capital/daily` returned UTC cutoff, separated realized and unrealized fields, and marked the +250% objective as an aspiration

## Not yet verified in this report

- GitHub CI for this branch
- Live wallet reconciliation
- Concurrent reservation races against two simultaneous database sessions

## Browser evidence

`/portfolio` rendered persisted Phase 9 values: starting capital 1000, equity 1050 after a classified deposit of 50, realized PnL 0, daily net return 0.0000, protected reserve 25, and reconciliation false with reason `paper_account_cash_or_equity_unwritten`. The +250% objective was labelled aspiration only. Live PnL stayed unavailable. The earlier reservation `r1` later expired under the five-minute reservation policy, after which reserved capital returned to 0 and available capital to 1025.

## Honesty

Existing TAE, paper, and RME reservation services were reused. Missing live fills, unconfigured paper capital, and unverified fees stay unavailable. Phase 9 is not marked complete.
