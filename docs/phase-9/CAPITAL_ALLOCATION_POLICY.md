# Capital allocation policy

Allocation recommendations reuse CapitalEfficiency constraints and add evidence requirements.

A recommendation stays ineligible when any of these are missing or breached:

- available capital
- requested size
- executable liquidity
- executable exit capacity
- strategy validation
- concurrent position limit
- drawdown limit
- protected reserve
- token or portfolio exposure limits

The CapitalEfficiency specialist no longer assumes a hardcoded `$50,000` liquidity figure. Missing liquidity stays unverified.

Recommendations include reasoning and evidence. They do not authorize trades. RME remains the independent authorizer.

Phase 9 reservations lock the risk book, are idempotent by key, and refuse amounts that would overspend unreserved capital after the protected reserve.
