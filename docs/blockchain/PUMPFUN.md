# Pump.fun intelligence

Phase 1 adds Pump.fun discovery, decoding, curve monitoring, creator evidence, graduation checks, and PumpSwap pool verification inside MTIP. The listener does not submit trades.

## Architecture

Logical components live in `backend/src/mtip/pumpfun/`:

| Component | Module |
|---|---|
| PumpFunProvider | `provider.py` |
| PumpFunLaunchListener | `listener.py` |
| PumpFunTradeDecoder | `decoder.py`, `codec.py` |
| BondingCurveMonitor | `curve.py` |
| CreatorWalletTracker | `creator.py` |
| GraduationDetector | `graduation.py` |
| PumpSwapMonitor | `pumpswap.py` |
| PumpFunEventProcessor | `engine.py`, `persist.py` |

The `pumpfun` worker polls Pump.fun HTTP `currently-live`, Solana program signatures for `6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P`, bonding-curve accounts, and PumpSwap accounts owned by `pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA`.

Helius remains an optional RPC URL. Keys stay server-side.

## Formulas

Bonding-curve progress:

`progress = (793100000000000 - real_token_reserves) / 793100000000000`

Complete curves report `1`. Missing or inconsistent reserves stay unavailable.

Curve price in SOL:

`price_sol = (virtual_sol_reserves / 1e9) / (virtual_token_reserves / 1e6)`

## Persistence

Alembic revision `0027_pumpfun_intelligence` adds:

`pumpfun_tokens`, `pumpfun_bonding_curves`, `pumpfun_trades`, `pumpfun_creators`, `pumpfun_graduations`, `pumpfun_pools`, `pumpfun_events`

Checkpoints reuse `ingestion_checkpoints` with worker `mtip-pumpfun`. Duplicate signatures are rejected by `pumpfun_events.idempotency_key`.

## APIs

- `GET /api/v1/pumpfun/status`
- `GET /api/v1/pumpfun/launches`
- `GET /api/v1/pumpfun/tokens/{mint}`
- `GET /api/v1/pumpfun/events`

These routes return persisted rows only. Direct execution is rejected.

## Agent handoff

Decoded launches publish `pumpfun.*` events on topic `mtip.pumpfun`. MAE consumes that topic and loads Pump.fun facts for Scout through Logger. Filter, Analyst, Risk, Executor, and RME remain independent. The Pump.fun worker cannot create orders or sign.

## HTTP repair

`PumpFunClient.newest` and `search` fall back to `currently-live` when the older public paths return errors. On-chain decoding does not depend on those HTTP paths.

## Limitations

- Public RPC rate limits still apply.
- Historical backfill is bounded by `MTIP_PUMPFUN_BACKFILL_LIMIT`.
- Graduation is recorded from curve completion plus a verified PumpSwap account. A migrate instruction was not present in the sampled program window.
- Live Pump.fun execution is out of scope for Phase 1.
- This integration is not production-ready solely because the worker starts. Decoding, persistence, recovery, and tests must pass in the target environment.
