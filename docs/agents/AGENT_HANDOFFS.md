# Agent handoffs

Handoff order is fixed in `HANDOFF_PREDECESSOR`:

1. Scout
2. Filter, after Scout
3. Analyst, after Filter
4. Risk, after Analyst
5. Executor, after Risk
6. Logger, after Executor

Each agent receives verified facts already loaded for the token, plus the previous decision. The orchestrator rejects a handoff that skips its predecessor.

Filter fallback copies the MCIE verdict. Analyst fallback rejects when Filter did not pass or the opportunity is not `scored`. Risk and Executor fallback suspend new proposals when Grok is unavailable.

The latest acceptance audit marked six-agent handoffs **PARTIAL** because live Grok calls were unverified. Fallback handoffs themselves completed and suspended proposals.
