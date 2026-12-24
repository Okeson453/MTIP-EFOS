# Agent catalog

| Agent | Class | Model setting | Responsibility |
|---|---|---|---|
| Scout | classifier | `MTIP_XAI_CLASSIFIER_MODEL` | Discover candidate tokens from verified market facts |
| Filter | reasoning | `MTIP_XAI_REASONING_MODEL` | Apply MCIE security verdicts |
| Analyst | reasoning | `MTIP_XAI_REASONING_MODEL` | Interpret opportunity scores |
| Risk | reasoning | `MTIP_XAI_REASONING_MODEL` | Recommend risk posture; cannot override RME |
| Executor | reasoning | `MTIP_XAI_REASONING_MODEL` | Propose a trade; cannot sign or broadcast |
| Logger | classifier | `MTIP_XAI_CLASSIFIER_MODEL` | Record the handoff outcome |

Schemas live in `backend/src/mtip/mae/schemas.py`. Prompts live in `backend/src/mtip/mae/prompts.py`. Heartbeats persist to `agent_heartbeats`. Cached Grok intelligence persists to `grok_intelligence_cache` with `MTIP_MAE_CACHE_TTL_SECONDS`.

Agents cannot sign, hold private keys, bypass MCIE, or bypass RME.
