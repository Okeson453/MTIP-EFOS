# EOIU Phases 1–5 re-verification

Date: 2026-12-31  
Baseline: `main` at `ebb8717`

This re-verification inspected current source against the EOIU directive and the unresolved review findings on the merged Phase 1–5 pull requests. Later phases 6–10 were left in place.

## Findings fixed

| Phase | Finding | Fix |
|---|---|---|
| 1 | Signer registration looked up keys only by `key_id`, so an existing chain/address row could collide with the unique constraint | Reuse the existing chain/address row, including case-insensitive address match, and update `key_id` |
| 2 | WhaleTracker skipped holders below the 1% cutoff before reading the prior snapshot | Continue previously tracked whales so a drop below 1% can record `distribution_exit` |
| 3 | Social authenticity ignored MCIE wash failures because it looked for `status == "fail"` | Treat `passed is False` as wash evidence |
| 3 | Missing social listings returned `unverified` before high-volume/low-holder evidence | Classify artificial market evidence even when listings are absent |
| 3 | Narrative acceleration treated a zero prior count as a raw fold ratio | Leave acceleration unavailable when the prior count is zero |
| 3 | Social activity acceleration was missing, and re-observation overwrote first-seen listing timestamps | Keep first `observed_at`, record social listing acceleration from those timestamps, and expose cross-platform listing coverage |
| 4 | Forecast `probability` stored the walk-forward hit rate and marked the row calibrated | Keep probability unavailable; store hit rate as validation accuracy; record drift when the latest out-of-sample rate falls by 0.10 or more |
| 5 | Partial GoPlus records defaulted missing honeypot and sell flags to safe | Quarantine unless `is_honeypot`, `cannot_sell_all`, and `sell_tax` are explicit |
| 5 | EVM screening always selected the newest 12 tokens | Rotate by missing or oldest intelligence report |
| 5 | Opportunity scoring accepted weights, but the MSE cycle never loaded configured weights | Load `MTIP_OPPORTUNITY_SCORE_WEIGHTS` when set |

## Remaining limits

- Live signing and broadcast stay fail-closed.
- EVM wallet-history reconstruction remains blocked: EVM adapters can read a transaction by hash, but they do not expose address history.
- Influencer reliability and bot engagement stay unavailable without an attributable account feed.
- Forecast probabilities stay unavailable until a direction-specific calibration exists. Models still cannot influence live trading.
- `/metrics` remains public for scrapers and does not expose secrets.
