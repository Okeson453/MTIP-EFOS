# Decision provenance

Every MAE decision stores the agent name, correlation id, input facts hash, output payload, model or fallback source, and timestamps in `agent_decisions` and `agent_executions`.

## Provenance fields

- Facts come from persisted MCIE, MSE, HTIS, and WIE rows
- Grok responses, when present, are schema-validated
- Fallback responses set `evidence.source=deterministic_fallback`
- Logger records the handoff summary
- Audit events record the cycle

`GET /api/v1/mae/decisions/{decision_id}` returns one decision. Missing decisions return 404. Placeholder agent outputs are never shown in the terminal.

Cost provenance is separate: `/api/v1/mae/costs` reports tokens and, only when configured, estimated cost.
