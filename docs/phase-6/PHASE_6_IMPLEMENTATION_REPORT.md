# Phase 6 implementation report

Date: 2026-12-31  
Stack parent: Phase 5 momentum continuation on `cursor/phase-5-momentum-continuation-3e7e`

Phase 6 upgrades existing momentum, lifecycle, MAE, and position-management paths. It does not create a separate trading system. Phase 6 is not marked complete: live decision lifecycle and CI acceptance are still unverified.

## Repository inspection

| Requirement | Status | Existing capability |
|---|---|---|
| Multi-timeframe market analysis | EXISTS | Phase 5 `momentum.engines.multi_timeframe` refuses unsupported intervals |
| Buy/sell pressure, whale flow, exit capacity | EXISTS | Phase 5 continuation engine |
| EarlyMomentum score | EXISTS | `intel.engines.early_momentum` |
| Older lifecycle stages | NEEDS UPGRADE | `launch/accumulation/expansion/distribution/decline` and Pump.fun stages |
| Walk-forward direction validation | EXISTS | `intel.predictive.walk_forward_direction` |
| Predictive dashboard | NEEDS UPGRADE | `/market/predictive` showed forecasts and legacy stages only |
| Eight-stage lifecycle prediction | MISSING | Added in Phase 6 |
| Structured continuation/exhaustion/reversal probabilities | MISSING | Added in Phase 6 |
| Token momentum/lifecycle/history/alert/performance APIs | MISSING | Added under `/api/v1/predict` |
| MAE structured Phase 6 payloads | NEEDS UPGRADE | Phase 5 continuation facts existed; Phase 6 adds agent payloads |
| Live execution and live model influence | BLOCKED | Paper default; `influence_live` stays false |
| 15-second candles when source resolution is coarser | BLOCKED | Unsupported intervals stay unavailable |
| Historical replay on a populated database | BLOCKED | Local Postgres was unavailable |

## Files changed

- `backend/src/mtip/predict/engines.py`
- `backend/src/mtip/predict/engine.py`
- `backend/src/mtip/db/models/predict.py`
- `backend/alembic/versions/0032_phase6_predictive.py`
- `backend/src/mtip/workers/predict.py`
- `backend/src/mtip/api/routes/predict.py`
- `backend/src/mtip/mae/persist.py`
- `backend/src/mtip/profit/engine.py`
- `frontend/src/app/market/predictive/page.tsx`
- `backend/tests/test_phase6_predict.py`

## Migrations

`0032_phase6_predictive` revises `0031_momentum_continuation` and creates:

- `momentum_intelligence_scores`
- `lifecycle_predictions`
- `lifecycle_prediction_transitions`
- `predictive_signals`
- `prediction_outcomes`
- `momentum_alerts`

## API routes

- `GET /api/v1/predict/status`
- `GET /api/v1/predict/momentum/{address}`
- `GET /api/v1/predict/lifecycle/{address}`
- `GET /api/v1/predict/history`
- `GET /api/v1/predict/alerts`
- `GET /api/v1/predict/performance`

## Integration

Scout, Filter, Analyst, Risk, Executor, and Logger receive structured Phase 6 facts. Executor recommendations still require RME authorization. Profit-state decisions may consume paper recommendations, but they cannot loosen an existing FULL_EXIT or EMERGENCY_REVIEW and they do not authorize trades.

## Known limitations

- Public bar resolution may be coarser than 15 seconds.
- Holder growth stays unavailable until holder snapshots exist.
- USD volume-to-liquidity uses persisted 60-minute USD volume when present.
- Unvalidated models are not promoted to live influence.
- Alembic upgrade was not run locally because Postgres was unavailable.
