# Compounding engine

Compounding uses realized net PnL only.

1. Reconstruct confirmed paper exits and realized net PnL, including verified fees.
2. If reservations remain active, do not release additional compounded capital.
3. If compounding is enabled and realized PnL is positive, reinvest the configured fraction.
4. If realized PnL is negative, reduce compounded capital.
5. Preserve the protected reserve when computing deployable capital.
6. Record a compounding event.

Unrealized profit is never compounded. Compounding never overrides position-size, exposure, drawdown, or RME limits.

When a Phase 9 snapshot exists, RME paper capital uses the compounded capital figure. If no snapshot exists, RME continues to use owner-configured paper capital.
