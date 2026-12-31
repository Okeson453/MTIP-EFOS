# Portfolio accounting

Phase 9 reads the existing paper account, paper trades, open paper positions, RME reservations, and classified cashflows. It does not invent a second cash book.

## Tracked values

- Starting capital from owner-configured paper capital
- Start-of-day equity from the first paper equity snapshot at or after UTC midnight
- Current equity from the paper account when present
- Available, reserved, and deployed capital
- Realized net PnL and unrealized PnL, kept separate
- Gross PnL when fees are verified
- Cashflow net for deposits, withdrawals, transfers, and airdrops
- Protected reserve

Deposits, withdrawals, transfers, and airdrops change capital. They are never classified as trading profit.

## Reconciliation

Paper cash is reconstructed from starting capital and filled trades, then adjusted by classified cashflows. The snapshot records whether the paper account equity matches the reconstructed equity. Live chain-balance reconciliation stays unavailable until complete verified balances exist.

Missing fees, prices, or starting capital leave the corresponding field unavailable.
