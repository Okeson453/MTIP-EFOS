# Phase 6 model validation report

Model version: `phase6.momentum.v1`  
Lifecycle version: `phase6.lifecycle.v1`

## Method

- Features use observations at or before the prediction timestamp.
- Outcomes use the next persisted bar after the prediction.
- Walk-forward direction validation reuses the existing EarlyMomentum splitter.
- False positives are continuation predictions followed by a non-positive later return.
- False negatives are non-continuation predictions followed by a positive later return.
- `influence_live` remains false.
- Unvalidated models are not auto-promoted.

## Current result

A populated historical database was not available in this environment. Walk-forward and outcome evaluation code is implemented and unit-tested. Live calibration remains unverified.

| Check | Status |
|---|---|
| Leakage guard | VERIFIED in unit tests |
| False-positive / false-negative labels | VERIFIED in unit tests |
| Walk-forward helper reused | VERIFIED |
| Out-of-sample run on persisted history | PARTIAL |
| Calibration | PARTIAL |
| Live promotion | BLOCKED |
