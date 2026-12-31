# Phase 7 strategy registry

The registry stores one current record per persisted `trading_strategies` row and appends a version record whenever the strategy version changes.

Each record includes strategy ID, name, category, version, entry and exit rules, required market data, risk constraints, sizing rules, supported chains and venues, parameters, and lifecycle status.

Lifecycle states are `DRAFT`, `BACKTESTING`, `VALIDATION`, `SHADOW`, `PAPER`, `APPROVED`, `LIVE`, `SUSPENDED`, and `RETIRED`.

A modification creates a new version record. Retirement does not delete historical performance or tournament evaluations.
