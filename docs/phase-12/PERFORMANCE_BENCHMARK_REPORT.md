# Phase 12 performance benchmark report

Date: 2026-12-31  
These are local measurements from this VM. They are not production capacity claims.

Method: authenticated `GET` requests, 5 samples each, after login. Latencies are wall-clock milliseconds from the local client.

## API latency

| Route | Status | p50 ms | max ms |
|---|---|---|---|
| `/api/v1/dashboard/status` | 200 | 14.3 | 39.8 |
| `/api/v1/capital/status` | 200 | 9.6 | 19.7 |
| `/api/v1/capital/daily` | 200 | 7.8 | 12.8 |
| `/api/v1/pumpfun/status` | 200 | 10.1 | 25.5 |
| `/api/v1/copytrade/status` | 200 | 30.5 | 44.0 |
| `/api/v1/profit/status` | 200 | 6.8 | 14.5 |
| `/api/v1/momentum/status` | 200 | 33.1 | 43.1 |
| `/api/v1/predict/status` | 200 | 46.2 | 55.1 |
| `/api/v1/tournament/status` | 200 | 10.7 | 20.6 |
| `/api/v1/multichain/status` | 200 | 26.7 | 53.4 |
| `/api/v1/rme/status` | 200 | 16.2 | 31.2 |
| `/api/v1/mle/status` | 200 | 10.0 | 18.1 |
| `/api/v1/deployment/readiness` | 200 | 15.7 | 25.3 |
| `/api/v1/aal/health` | 200 | 4.7 | 5.9 |
| `/api/v1/aal/audit/verify` | 200 | 19.9 | 118.8 |

## Other measured timings

| Measurement | Result |
|---|---|
| Jupiter quote `GET /api/v1/mle/quote`, 3 samples | 73.8 ms, 56.2 ms, 57.5 ms; `available=true`, venue jupiter |
| Websocket first snapshot | 112.7 ms |
| Websocket second snapshot | 2020.8 ms, matching the 2 second dashboard loop |
| Concurrent load, 160 capital-status requests, 20 workers | 1.613 s total; p50 166.3 ms; p95 320.1 ms; max 404.5 ms; 0 errors |
| Latest accounting snapshot query | `EXPLAIN ANALYZE` execution time 0.067 ms |

Quote retrieval succeeded against the public Jupiter path. Transaction construction, submission, and confirmation latencies were not measured because live broadcast stayed blocked.

## Process sample

At one sample after workers started:

| Process | CPU % | RSS KB |
|---|---|---|
| API uvicorn | 26.6 | 149080 |
| MCIE worker | 8.0 | 643252 |
| HTIS worker | 9.5 | 120720 |
| Frontend next-server | 0.6 | 198524 |
| Other workers | about 0.7 to 3.6 | about 102000 to 210000 |

CPU figures are process lifetime averages from `ps`, not a dedicated profiler run.

## Not measured

- Event-ingestion latency as a dedicated histogram
- Signal-processing latency separate from API reads
- Risk-authorization latency under a successful approval
- Transaction construction, submission, and confirmation latency
- RPC request volume counters
- Retry-rate counters

No optimization was applied from these local numbers. The concurrent capital-status load raised p50 from about 10 ms to 166 ms. That is a local bottleneck observation, not a production benchmark.
