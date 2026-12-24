"""Six-agent orchestration. Implemented in Phase 7.

Mandatory handoff: Scout → Filter → Analyst → Risk → Executor → Logger.
Agents never receive private keys or unrestricted treasury access.
"""

from mtip.core.subsystems import AGENT_HANDOFF

PHASE = 7
CODE = "MAE"
AGENTS = AGENT_HANDOFF
