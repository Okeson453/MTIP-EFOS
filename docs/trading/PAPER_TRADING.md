# Paper trading

Paper mode is the default. HRE paper trading uses real ingested prices and an independent ledger.

## Accounting

- `paper_accounts` holds cash, capital, and realized PnL
- `paper_trades` holds labelled paper fills
- Unconfigured `MTIP_PAPER_CAPITAL_USD` blocks new entries
- Buys reduce cash by notional plus fees
- Sells increase cash by notional minus fees
- Realized PnL is fee-inclusive FIFO

## Controls

Paper entries call RME `evaluate_pre_trade`. Emergency suspension blocks new paper entries. Stop-loss and trailing-stop exits close paper positions from later observed prices.

## Validation

`POST /api/v1/hre/paper/validation` is owner-authenticated. It exercises open, merge, close, fees, slippage, delay, stop-loss, and trailing-stop against persisted observations. Live orders, live positions, and live realized PnL stay untouched.

## Shadow portfolio

The shadow book follows qualified wallets without risking capital. Shadow PnL is labelled shadow.

## Current maturity

Paper trading is operational. The latest snapshot recorded paper cash `9924.72212210` and realized PnL `-75.27341875`, matching TAE paper realized PnL.
