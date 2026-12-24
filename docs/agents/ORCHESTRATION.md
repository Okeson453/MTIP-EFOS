# Orchestration

`MaeOrchestrator` in `backend/src/mtip/mae/orchestrator.py` runs the cycle.

## Cycle

1. Check market-data integrity.
2. Set runtime status from Grok configuration and recent client health.
3. Select up to `MTIP_MAE_TOKEN_LIMIT` tokens.
4. Load verified facts, including MCIE verdict and opportunity score.
5. Run the six-agent handoff, using Grok when configured or deterministic fallback otherwise.
6. Persist executions, decisions, heartbeats, and audit events.
7. Publish cycle completion.

Owner-triggered runs use `POST /api/v1/mae/runs`. Status is available at `/api/v1/mae/status`, `/api/v1/agents/status`, `/api/v1/mae/heartbeats`, `/api/v1/mae/executions`, `/api/v1/mae/decisions`, `/api/v1/mae/proposals`, and `/api/v1/mae/costs`.

## Grok client

The official xAI client uses `MTIP_XAI_BASE_URL`, timeout, retries, and a minimum interval. Token usage is recorded. Cost is recorded only when list prices are configured. Missing prices never invent a dollar cost.

## Current status

`MTIP_XAI_API_KEY` is unset. Runtime status is `degraded_no_xai_key`. New trade proposals stay suspended. This is expected fail-closed behavior, not a live Grok deployment.
