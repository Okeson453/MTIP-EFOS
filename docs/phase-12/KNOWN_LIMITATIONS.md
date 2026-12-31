# Phase 12 known limitations

Date: 2026-12-31

## Blockers for live operation

- Live trading, signer, trading wallet key, live capital, and MFA are not configured.
- No chain has verified security and authorized execution.
- Live fills, live PnL, and live balance reconciliation are unavailable.
- Kafka authentication is not implemented.
- Compose-based fleet restart was not available in this environment.

## Accounting and risk

- Database `risk_config.paper_capital_usd` was 10000 at the final snapshot, while the process environment set `MTIP_PAPER_CAPITAL_USD=1000`. The database value wins.
- A capital-basis change left start-of-day equity at 1050 and produced a daily return of 9.54178030. The engine now withholds daily return when the stored baseline is below the current starting capital and equity is at least that capital. Daily return was unavailable at the final snapshot.
- Paper drawdown previously double-counted realized PnL and kept a high-water mark from the larger capital basis. Paper drawdown now uses paper-account equity. Older `ledger` equity snapshots remain in the table and are no longer the paper high-water series.
- An open paper position caused new paper buys to be rejected with `correlated_exposure_unverified`.
- Live wallet reconciliation remains unavailable.
- Weekly and monthly realized PnL remain unpublished.

## Copy, profit, and tournament

- Copy trading was disabled at runtime. Closed follower PnL was not observed.
- Copy monitoring polls persisted trades. It does not use a long-lived wallet subscription.
- Profit thresholds remain evaluation points. Live exits were not executed.
- Tournament LIVE promotion remains blocked. Backtest and shadow results are not live profitability.
- Strategy samples were `insufficient_sample`.

## Security residuals

- Access token remains in `sessionStorage`.
- Development Redis is unauthenticated.
- Signer internal token is shared.
- Emergency sells skip some entry gates.
- MEV protection is heuristic.
- `/metrics` is unauthenticated.

## Operations and frontend

- Docker Compose is unavailable on this VM, so the Compose restart test skipped.
- Kafka interruption was not executed.
- Transaction construction, submission, and confirmation latencies were not measured.
- Overview max drawdown and risk drawdown can disagree because they read different books.
- Risk page chain-book hint can stay generic while chain books are populated.
- Some ratios render without a percent label.
- Accessibility scanning was not run.
- Grok remains unconfigured, and the six agents report `degraded_no_xai_key`.

## Non-claims

Paper PnL, quote success, passing tests, and a running adapter do not prove live execution or profitability.
