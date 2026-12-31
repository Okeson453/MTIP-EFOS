# Phase 7 strategy evolution policy

Promotion is sequential:

`DRAFT → BACKTESTING → VALIDATION → SHADOW → PAPER → APPROVED → LIVE`

`PAPER` and `APPROVED` require a minimum sample, walk-forward pass, and out-of-sample pass. A strategy cannot promote itself to `LIVE`. Live activation requires explicit authorization and remains blocked while live trading is disabled.

Underperformance is classified as regime mismatch, data-quality problems, execution degradation, parameter instability, or genuine decay. The recommended actions are re-evaluate, re-optimize, suspend, or later restore. Retirement preserves history.

Allocation recommendations consider validated status, drawdown, and remaining paper capital. They do not bypass RME and cannot reserve the same capital twice. A reservation request is refused when it would exceed available capital.
