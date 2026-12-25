# MTIP performance and optimization benchmark report

Date: 2026-12-25  
Stack under test: Docker Compose on this host after the source-code audit remediations.  
Constraint: no security, signer, or risk control was weakened to reduce latency. Paper remains the default. Live trading stayed fail-closed.

This report records measured numbers only. Private API samples after SEC-02 used a Bearer token from `POST /api/v1/auth/login`. An earlier unauthenticated baseline in `/tmp/mtip-latency-before.json` was captured before default-deny auth and is not comparable.

Companion remediation report: [MTIP_SOURCE_CODE_AUDIT_REMEDIATION_REPORT.md](MTIP_SOURCE_CODE_AUDIT_REMEDIATION_REPORT.md)

## 1. Method

- 20 sequential samples per endpoint after one warmup request.
- Concurrent probe: 24 requests, 8 workers.
- Percentiles use linear interpolation on the sorted sample list.
- Database plans are `EXPLAIN (ANALYZE, BUFFERS)` against the live TimescaleDB.
- Event-loop blocking check: concurrent `/health` stayed near single-digit milliseconds while dashboard and scanner latency rose under 8-way load, which is consistent with query and pool work rather than a blocked health handler.
- Worker duration: ingestion cycle completion timestamps in container logs.
- Memory and CPU: `docker stats --no-stream`.
- Frontend sizes: `next build` route table.

The official after measurement was taken at `2026-12-25T01:02:52Z` after the rebuilt stack was healthy and idle. A measurement taken while Playwright was running was discarded because it was not comparable.

## 2. API latency, before and after

Authenticated post-security baseline versus the same script after optimization.

| Endpoint | Before p50 / p95 / p99 ms | After p50 / p95 / p99 ms | Delta p50 / p95 / p99 ms |
|---|---|---|---|
| `GET /health` | 1.00 / 1.18 / 1.21 | 1.06 / 1.47 / 1.63 | +0.06 / +0.29 / +0.42 |
| `GET /ready` | 2.96 / 3.97 / 4.51 | 3.08 / 3.78 / 3.83 | +0.12 / -0.19 / -0.68 |
| `GET /metrics` | 18.86 / 19.91 / 22.22 | 18.28 / 19.30 / 20.27 | -0.58 / -0.61 / -1.95 |
| `GET /api/v1/system/status` | 17.37 / 21.44 / 23.91 | 14.67 / 20.44 / 26.12 | -2.70 / -1.00 / +2.21 |
| `GET /api/v1/dashboard/status` | 34.42 / 39.58 / 46.33 | 29.64 / 32.04 / 33.89 | -4.78 / -7.54 / -12.44 |
| `GET /api/v1/mcie/scanner` | 26.03 / 38.61 / 137.07 | 18.80 / 22.00 / 22.00 | -7.23 / -16.61 / -115.07 |
| `GET /api/v1/rme/status` | 37.34 / 49.35 / 130.79 | 37.32 / 156.01 / 164.84 | -0.02 / +106.66 / +34.05 |
| `GET /api/v1/mle/readiness` | 13.12 / 16.83 / 16.97 | 11.86 / 15.49 / 16.44 | -1.26 / -1.34 / -0.53 |
| `GET /api/v1/portfolio` | 36.01 / 55.02 / 129.32 | 36.84 / 63.34 / 140.97 | +0.83 / +8.32 / +11.65 |
| `GET /api/v1/mae/status` | 20.28 / 25.71 / 25.81 | 18.96 / 26.04 / 26.61 | -1.32 / +0.33 / +0.80 |
| `GET /api/v1/wie/graph` | 58.45 / 191.29 / 201.89 | 53.95 / 172.71 / 208.31 | -4.50 / -18.58 / +6.42 |
| `GET http://127.0.0.1:3000/login` | 11.23 / 12.51 / 14.78 | 9.41 / 23.34 / 41.08 | -1.82 / +10.83 / +26.30 |
| `GET http://127.0.0.1:3000/` | 14.38 / 19.52 / 25.51 | 11.13 / 18.84 / 18.91 | -3.25 / -0.68 / -6.60 |

All official samples returned HTTP 200.

A later 40-sample diagnostic of `/api/v1/rme/status` measured p50 29.61 ms, p95 58.17 ms, p99 149.40 ms. That diagnostic is not a replacement for the official 20-sample after row. The official RME p95/p99 increase is tail noise on this host, not a p50 regression.

## 3. Concurrent load

| Probe | Before p50 / p95 / wall ms | After p50 / p95 / wall ms |
|---|---|---|
| `/health`, 8 workers, 24 requests | 7.56 / 8.29 / 25.04 | 7.30 / 7.90 / 23.21 |
| `/api/v1/dashboard/status` | 129.16 / 168.07 / 412.54 | 97.17 / 112.07 / 302.73 |
| `/api/v1/mcie/scanner` | 123.56 / 236.34 / 485.67 | 113.29 / 224.68 / 444.57 |

`/health` stayed fast under concurrency both before and after. Dashboard concurrent p50 fell by 31.99 ms.

## 4. Database plans

Largest table samples at baseline: `token_performance` chunk 54,445 rows, `processed_events` 141,453 rows, `tokens` 14,706 rows, `token_intelligence_reports` 1,265 rows.

| Query | Before | After |
|---|---|---|
| Dashboard scored-opportunity count | Seq scan, 581 buffers, execution 2.833 ms | Index-only scan on `ix_token_intelligence_reports_opportunity_status`, 2 buffers, execution 0.087 ms |
| Latest 50 intelligence reports | Seq scan + top-N sort, execution 8.043 ms on the joined scanner plan | Index scan backward on `ix_token_intelligence_reports_assessed_at`, execution 0.356 ms for the report lookup |
| Profitable 90d wallet count | Seq scan, 38 buffers, execution 0.517 ms | Index-only scan on `ix_wallet_performance_window_flags`, 3 buffers, execution 0.110 ms |
| Verified wallet relationships | Seq scan, execution 0.838 ms | Bitmap index scan on `ix_wallet_relationships_strength_observed`, execution 0.182 ms |
| Latest prices for 50 scanner tokens | Nested loop + sort, execution 3.112 ms | Same query shape; partial price index added as `ix_token_performance_token_price_observed` |
| Open paper positions | Index-only scan, execution 0.085 ms | Unchanged; already aligned |
| Latest market regime | Index scan, execution 0.056 ms | Unchanged |

TimescaleDB already had compression and retention jobs for the hypertables listed in `timescaledb_information.jobs`, including daily retention on `token_performance`. No retention window was shortened.

Alembic head is `0016_performance_indexes`. Upgrade and downgrade of that revision both succeeded.

## 5. Workers, memory, and CPU

Ingestion cycle completions before optimization were about 90 seconds apart, for example `00:44:35Z`, `00:46:06Z`, and `00:47:38Z`. That interval is dominated by provider I/O and the configured ingestion loop, not by the API process.

Idle `docker stats` after optimization:

| Container | CPU | Memory |
|---|---|---|
| `mtip-backend-1` | 0.13% | 129.7 MiB |
| `mtip-frontend-1` | 0.01% | 103.5 MiB |
| `mtip-postgres-1` | 0.42% | 663.6 MiB |
| `mtip-redis-1` | 0.55% | 56.32 MiB |
| `mtip-mcie-1` | 0.00% | 93.35 MiB |
| `mtip-wie-1` | 0.00% | 160.3 MiB |

Baseline idle backend memory was 142.6 MiB. After rebuild it was 129.7 MiB. These are snapshot values, not a leak proof.

## 6. Frontend bundle sizes

Shared First Load JS stayed 103 kB. Middleware stayed 34.4 kB.

| Route | Before size / First Load JS | After size / First Load JS |
|---|---|---|
| `/` | 190 B / 106 kB | 190 B / 106 kB |
| `/portfolio` | 6.01 kB / 112 kB | 6.54 kB / 113 kB |
| `/risk` | 5.44 kB / 112 kB | 5.94 kB / 112 kB |
| `/wallets/clusters` | 2.8 kB / 109 kB | 3.3 kB / 109 kB |
| `/strategies` | 3.65 kB / 110 kB | 4.15 kB / 110 kB |
| `/backtesting` | 2.54 kB / 109 kB | 3.04 kB / 109 kB |

Route-size numbers rose slightly because `next/dynamic` adds a loader. The chart and cluster-graph modules are now split from those route entries. Shared First Load JS did not grow.

## 7. Changes made

- Batched dashboard, MAE, RME, and alert count queries.
- Batched RME exposure price, token, and chain lookups.
- Added Redis `MGET` for worker heartbeats.
- Added query-aligned indexes in `0016_performance_indexes`.
- Added provider cache fill locks, bounded the in-memory cache at 2,048 entries, and recorded provider/RPC plus quote/simulation/confirmation histograms.
- Rejected quotes older than 20 seconds and non-emergency proposals older than 300 seconds before execution.
- Parallelized independent MCIE provider lookups while leaving the six-agent MAE order unchanged.
- Bounded the MAE pending-token set and added 30-day `processed_events` retention.
- Stopped the AppShell 15-second dashboard poll while the dashboard WebSocket is connected.
- Lazy-loaded `SignalChart` and `ClusterGraph`.

## 8. Unchanged or infrastructure-bound bottlenecks

- `/metrics` remains about 18 ms because it serializes the Prometheus registry.
- `/api/v1/rme/status` p50 is unchanged at about 37 ms. Exposure, reservation, and live-accounting work still dominate that path. Risk checks were not cached or skipped.
- `/api/v1/portfolio` p50 is unchanged. Tail latency still moves with concurrent worker queries.
- `/api/v1/wie/graph` still serializes up to 200 relationship rows with evidence payloads.
- Ingestion and MCIE cycle time remain bound by public RPC and market-data providers, including Jupiter rate limits observed in worker logs.
- Live execution latency was not re-benchmarked because live broadcast stayed disabled.

## 9. Verification after optimization

- `ruff check` and `ruff format --check`: passed
- `mypy src`: passed
- Backend pytest excluding restart: 222 passed, 2 skipped, coverage 59% (18,185 statements, 7,541 missed)
- Restart persistence: 1 passed
- Frontend lint, typecheck, 15 unit tests, and `next build`: passed
- Playwright: 17 passed
- `GET /api/v1/rme/status`: `paper`
- `pip-audit` and `npm audit`: no findings
- Secret scan: 0 findings
