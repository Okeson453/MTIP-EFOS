# Agent architecture

MAE implements six agents: Scout, Filter, Analyst, Risk, Executor, and Logger.

## Permissions

| Agent | Allowed permissions |
|---|---|
| scout | `read_market`, `emit_discovery` |
| filter | `read_security`, `emit_verdict` |
| analyst | `read_quant`, `emit_score` |
| risk | `recommend_risk` |
| executor | `propose_trade` |
| logger | `write_audit` |

Forbidden for every agent: `sign_transaction`, `hold_private_key`, `bypass_mcie`, `bypass_risk`.

## Models

- Classifier agents Scout and Logger use `MTIP_XAI_CLASSIFIER_MODEL` (`grok-3-mini` by default).
- Reasoning agents Filter, Analyst, Risk, and Executor use `MTIP_XAI_REASONING_MODEL` (`grok-4` by default).
- `MTIP_XAI_FALLBACK_MODEL` defaults to `grok-3-mini`.

## Runtime statuses

`idle`, `running`, `degraded_no_xai_key`, `fallback_suspended`, `failed`.

When the xAI key is unset, MAE reports `degraded_no_xai_key` and uses deterministic fallback in `backend/src/mtip/mae/fallback.py`. Fallback Risk and Executor decisions suspend new proposals. Those records are labelled fallback.

## Isolation

Agents never receive raw prices they did not load from verified facts, never hold private keys, and never sign. The official xAI client lives in `backend/src/mtip/integrations/grok`. Live Grok calls are unverified in the current environment because `MTIP_XAI_API_KEY` is unset.

See [`docs/agents/`](../agents/ORCHESTRATION.md).
