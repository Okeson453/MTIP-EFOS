# Phase 0 — Performance report

Date: 2026-12-31  
Baseline: `main` at `c430c1704741250456fa525be33fa9248a66bb08`  
Rule: measured results are separated from unavailable telemetry. No application latency is invented.

## Measurement conditions

| Item | Observation |
|---|---|
| Host | Cloud audit VM, 4 vCPU |
| MTIP Compose stack | Not running. Docker daemon unavailable on this host. |
| Application API / DB / workers | Not measured in this audit |
| Public provider probes | Measured 2026-12-31 21:25–21:27 WAT |
| Method | 5 sequential `curl` samples per URL, 20s timeout, unless noted |
| Historical Compose benchmark | `docs/audits/MTIP_PERFORMANCE_OPTIMIZATION_REPORT.md` dated 2026-12-25, Alembic head then `0016`. Not re-measured here. |

## Measured public endpoint latency

Five-sample `time_total` from this host. Median is the middle of the five sorted samples.

| Target | HTTP results | Min ms | Median ms | Max ms | Notes |
|---|---|---|---|---|---|
| Solana mainnet `getHealth` | 200 × 5 | 85.8 | 93.6 | 100.1 | Public default RPC |
| Solana publicnode `getHealth` | 200 × 5 | 45.2 | 50.2 | 62.9 | Second default RPC |
| Pump.fun currently-live | 200 × 5 | 42.7 | 51.5 | 70.1 | Working Pump endpoint |
| Pump.fun newest (`PumpFunClient.newest`) | 404 × 5 | 42.5 | 47.5 | 55.3 | Endpoint missing, not a success latency |
| Jupiter SOL→USDC quote | 200 × 5 | 32.3 | 32.5 | 43.2 | Quote path works |
| Jupiter recent tokens | 429 then 200, later mixed 429/200 | 32.0 | — | 38.5 | Rate-limited under light probing |
| DEX Screener latest profiles | 429, 200, 429, 200, 200 | 37.1 | — | 42.6 | Intermittent 429 |
| DEX Screener SOL token pairs | 200 × 1 follow-up | — | — | — | Success after the profile probe |
| Raydium pool list | 200 × 1 | — | — | — | Success |
| RugCheck USDC report | 200 × 1 | — | — | — | Success |

These numbers are client-observed HTTP times from this VM. They are not MTIP ingestion-cycle latency, queue delay, or confirmation latency.

## Measured integration failures that affect performance and coverage

- Pump.fun `newest`, `search-unrestricted`, and `/coins/{mint}` returned 404. Ingestion treats provider errors as empty lists (`_safe_list`). Discovery then depends on `currently_live` and other feeds.
- Jupiter lite API returned HTTP 429 on several recent-token and price calls. The HTTP provider retries 429. Integrity can still pass if another market feed returns rows.
- DEX Screener profile polling also returned 429 during the same window.

## Unavailable measurements

The following were requested and are **unavailable** in this environment because the MTIP stack was not running and no live worker telemetry was present:

| Metric | Status |
|---|---|
| Market-data ingestion cycle latency | Unavailable |
| Event-processing latency | Unavailable |
| Queue delays / consumer lag | Unavailable |
| Transaction submission latency | Unavailable; live broadcast blocked by default |
| Confirmation latency | Unavailable |
| Database query performance | Unavailable; no local TimescaleDB |
| Worker utilization | Unavailable |
| Process memory and CPU | Unavailable for MTIP processes |
| Failure and retry rates | Unavailable from runtime metrics |

Do not treat the 2026-12-25 Compose benchmark as current. That report measured a previous schema head and a running stack. It remains historical evidence only.

## CI timing observed from logs

Latest main CI backend job:

- Pytest: 261 passed, 5 skipped, 147.60s
- Full backend job: about 4 minutes including services
- Timescale during that job logged `failed to launch job ... Retention Policy ... out of background workers`

Frontend unit tests: 15 passed in 156 ms. Production build completed in the same CI run.

## Configured intervals, not measured runtimes

These are settings, not observations of a running stack.

| Worker | Default interval |
|---|---|
| ingestion | 30s |
| mcie | 45s |
| htis | 60s |
| wie | 75s |
| mse | 90s |
| mae | 60s, token batch 8 |
| rme | 30s |
| hre | 60s |
| mle | 45s |
| tae | 45s |
| aal | 20s |
| deployment | 30s |
| signer heartbeat | 15s |

Ingestion samples 4 pool transactions and 3 wallets per cycle. MAE reassess skip is 600s. Provider cache TTL default is 15s. Heartbeat TTL default is 180s.

## Reliability properties relevant to latency

- HTTP provider retries 429 and 5xx with backoff and a circuit breaker (`providers/http.py`, `circuit.py`).
- Kafka publish retries up to 5 times, then DLQ.
- MAE/RME consumers use auto-commit and `latest` offset reset. After downtime, backlog is not replayed.
- Confirmation is poll-based after broadcast. Live confirmation was not exercised.
- Public RPC and lite market APIs rate-limit. That is an operational constraint, not a measured MTIP bottleneck.

## What later phases must measure on a running stack

1. Ingestion cycle duration and Pump.fun success/404 rates after the client is repaired.
2. MAE cycle duration with and without Grok.
3. RME assess-to-authorize latency.
4. Jupiter quote-to-broadcast-to-confirm latency on a non-production signer.
5. Redis/Kafka lag and DLQ depth.
6. Database plans for `positions`, `orders`, and holder snapshot queries.
7. Worker RSS/CPU from Compose stats.

Until those runs exist, platform performance remains unmeasured for this Phase 0 baseline except for the public probes above.
