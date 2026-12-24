# Token security

MCIE inspects persisted tokens and writes `token_intelligence_reports`.

## Checks

Implemented inspections include mint authority, freeze authority, sellability and honeypot behavior, LP lock or burn, holder concentration, developer history, bundled launch, sniper concentration, and RugCheck/GoPlus corroboration when those providers return evidence.

## Verdicts

`backend/src/mtip/mcie/screening.py`:

- Any failed required check → `reject`
- Else any unverified required check → `quarantine`
- Else → `pass`

Unverified properties are never treated as safe. Opportunity scoring requires `pass`.

## Thresholds

- `MTIP_SCREEN_TOP10_HOLDER_MAX_PCT` default `0.25`
- `MTIP_SCREEN_MIN_VOLUME_60M_USD` default `40000`

Owner or operator can read and update screening through `/api/v1/mcie/screening`.

## Current maturity

Security verification is operational and fail-closed. The latest acceptance snapshot recorded 851 reject, 3 quarantine, and 0 pass. Scores stayed blocked because no token had a pass verdict.
