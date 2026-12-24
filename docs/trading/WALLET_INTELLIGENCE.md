# Wallet intelligence

HTIS reconstructs wallet history and ranks traders from realized performance.

## Reconstruction

- Default history window: `MTIP_HTIS_HISTORY_DAYS=90`
- Signature paging: `MTIP_HTIS_SIGNATURE_PAGES` and `MTIP_HTIS_SIGNATURE_PAGE_SIZE`
- Per-cycle bounds: `MTIP_HTIS_WALLET_LIMIT`, `MTIP_HTIS_TX_LIMIT`
- Incomplete histories stay `incomplete`

## Metrics

Rankings use realized PnL, win rate, profit factor, max drawdown, Sharpe, sample size, and completeness. Unrealized-only rows are not marked profitable.

## Classification

`backend/src/mtip/htis/classify.py`:

- `smart_money`: realized profit, at least 5 priced trades, win rate ≥ 0.55, profit factor ≥ 1.3 when available
- `consistently_profitable`: realized profit, at least 8 priced trades, win rate ≥ 0.50, consistency ≥ 0.60
- `early_buyer`: at least 2 reconstructed early entries

## APIs

`/api/v1/htis/status`, `/wallets`, `/rankings`, `/smart-money`, watchlists, and reconstruction jobs.

The latest acceptance snapshot reconstructed 35 wallets and identified 2 profitable realized wallets.
