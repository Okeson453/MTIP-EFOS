# Phase 12 failure recovery report

Date: 2026-12-31

## Executed recoveries

| Failure | Result |
|---|---|
| HRE worker crash | API `/ready` stayed 200. HRE was restarted and `mtip:hre:heartbeat` returned |
| API process restart | Token count stayed 4878. Paper cash stayed 1050 at that checkpoint. Audit verification stayed ok and the event count did not go backwards. Mode stayed paper |
| Redis shutdown | `/ready` returned 503, Redis down. After restart, `/ready` returned 200 and heartbeats returned. Workers stayed up |
| Postgres shutdown | `/ready` returned 503, database down. After restart with the original config file, `/ready` returned 200. Paper cash, equity, mode, and token count survived |
| Duplicate reservation | Idempotent replay returned the existing reservation |
| Concurrent reservations | One request succeeded and the overlapping request was rejected |
| Emergency stop | Mode changed to `emergency_suspension`, new entries were blocked, reset returned paper |
| Failed paper sells | Paper book recorded failed sell rows; no live resubmit path was invoked |
| Unauthenticated access | Private routes returned 401; websocket returned 403 |

## Not executed

| Failure | Reason |
|---|---|
| Compose service restart | `docker compose` is not installed. `tests/test_restart_persistence.py` skips in this environment |
| Kafka/Redpanda stop | Process kill was not permitted |
| Live failed buy or sell | Live execution stayed blocked |
| Uncertain live broadcast | No live submission occurred |
| Provider outage injection | Public provider failures were observed only as normal fail-closed quote or security outcomes, not as a controlled outage test |
| Signer crash | Signer process was not running |

## Accounting after recovery

After the Postgres recovery, paper records remained readable. Later in the run, paper capital and fills changed while workers and tests ran. The final observed paper reconciliation was true. Live reconciliation stayed unavailable.

## Residual recovery limits

- Worker restart persistence is verified only for a local API process restart and individual worker restart, not for the Compose fleet test.
- Kafka recovery was not tested.
- Live uncertain-broadcast recovery is implemented in `backend/src/mtip/mle/engine.py` and was not exercised with a live submission.
- A capital-basis change can invalidate the stored start-of-day equity. The engine now withholds daily return instead of reporting the rebase as performance.
