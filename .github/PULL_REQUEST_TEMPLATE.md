## Summary

Describe the change and why it is needed.

## Honesty checklist

- [ ] Documentation matches implemented behavior
- [ ] Blocked, partial, reachability-only, or unconfigured capabilities are not described as production ready
- [ ] Missing prices, fills, scores, PnL, signatures, or Telegram receipts stay unavailable
- [ ] Paper, shadow, simulated, and live books remain separately labelled

## Verification

- [ ] `make lint`
- [ ] `make typecheck`
- [ ] `make test`
- [ ] Compose config validated when Docker files changed
- [ ] Alembic head remains single and migrations apply when schema changed

## Risk

Note any impact on paper mode, live gates, signing isolation, or audit integrity.
