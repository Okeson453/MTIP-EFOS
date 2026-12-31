"""Six-agent handoff orchestrator with fail-closed Grok usage."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from mtip.cache.redis import RedisClient
from mtip.config import Settings
from mtip.core.time import utcnow
from mtip.ingestion.publisher import IngestionPublisher
from mtip.integrations.grok.client import GrokClient, GrokResponseError, GrokUnavailableError
from mtip.logging import get_logger
from mtip.mae.fallback import apply_machine_gates, fallback_decision
from mtip.mae.persist import MaeStore, cache_key, facts_hash
from mtip.mae.prompts import AGENT_PROMPTS
from mtip.mae.schemas import AGENT_SCHEMAS
from mtip.mae.types import (
    AGENT_PERMISSIONS,
    AGENTS,
    CLASSIFIER_AGENTS,
    FORBIDDEN_AGENT_PERMISSIONS,
    HANDOFF_PREDECESSOR,
)
from mtip.providers.integrity import IntegrityStore
from mtip.rme.persist import RmeStore
from mtip.security.audit import record_audit_event

logger = get_logger(__name__)

VERIFIED_FACTS_TOOL = {
    "type": "function",
    "function": {
        "name": "get_verified_token_facts",
        "description": (
            "Return verified MTIP facts already loaded for this token. "
            "Never invents prices, fills, or security checks."
        ),
        "parameters": {
            "type": "object",
            "properties": {"token_id": {"type": "string"}},
            "required": ["token_id"],
            "additionalProperties": False,
        },
    },
}


class MaeOrchestrator:
    def __init__(
        self,
        settings: Settings,
        session: AsyncSession,
        publisher: IngestionPublisher,
        redis: RedisClient,
        grok: GrokClient | None = None,
    ) -> None:
        self.settings = settings
        self.session = session
        self.publisher = publisher
        self.redis = redis
        self.store = MaeStore(session)
        self.grok = grok or GrokClient(settings)
        self._grok_runtime_ok = settings.grok_configured

    def runtime_status(self) -> str:
        if not self.settings.grok_configured:
            return "degraded_no_xai_key"
        if not self._grok_runtime_ok:
            return "fallback_suspended"
        return "running"

    async def run_cycle(self, *, token_ids: list[uuid.UUID] | None = None) -> dict[str, Any]:
        correlation_id = uuid.uuid4()
        integrity = await self._integrity()
        status = self.runtime_status()
        await self._touch_heartbeats(status, {"cycle": "started"})
        analyzed = 0
        skipped = 0
        proposals = 0
        suspended = 0
        candidates: list[tuple[Any, Any]] = []
        if token_ids:
            for token_id in token_ids[: self.settings.mae_token_limit]:
                loaded = await self.store.load_token(token_id)
                if loaded is not None:
                    candidates.append(loaded)
        else:
            candidates = await self.store.load_candidates(self.settings.mae_token_limit)

        for report, token in candidates:
            result = await self.analyze_token(
                report,
                token,
                integrity=integrity,
                correlation_id=correlation_id,
            )
            if result["skipped"]:
                skipped += 1
            else:
                analyzed += 1
            proposals += int(result["proposal_created"])
            suspended += int(result["proposal_suspended"])

        status = self.runtime_status()
        summary = {
            "status": status,
            "analyzed": analyzed,
            "skipped": skipped,
            "proposals": proposals,
            "suspended": suspended,
            "grok_configured": self.settings.grok_configured,
            "correlation_id": str(correlation_id),
        }
        await self._touch_heartbeats(status, summary)
        await self.publisher.publish(
            "mae.cycle.completed",
            summary,
            idempotency_key=f"mae.cycle.completed:{utcnow().strftime('%Y%m%d%H%M%S')}",
            correlation_id=correlation_id,
        )
        await self.session.commit()
        return summary

    async def analyze_token(
        self,
        report: Any,
        token: Any,
        *,
        integrity: dict[str, Any],
        correlation_id: uuid.UUID,
    ) -> dict[str, Any]:
        grok_available = self.settings.grok_configured and self._grok_runtime_ok
        facts = self.store.facts_for(
            report, token, integrity=integrity, grok_available=grok_available
        )
        facts = await self.store.enrich_facts(facts, token.id)
        input_hash = facts_hash(facts)
        if await self.store.recent_same_hash(
            token.id, input_hash, reassess_seconds=self.settings.mae_reassess_seconds
        ):
            return {"skipped": True, "proposal_created": False, "proposal_suspended": False}

        history: dict[str, dict[str, Any]] = {}
        previous: dict[str, Any] | None = None
        for agent in AGENTS:
            predecessor = HANDOFF_PREDECESSOR[agent]
            if predecessor is not None and predecessor not in history:
                raise RuntimeError(f"{agent} cannot run before {predecessor}")
            self._assert_permissions(agent)
            payload, meta = await self._run_agent(
                agent,
                facts=facts,
                previous=previous,
                history=history,
                token_id=token.id,
                input_hash=input_hash,
                grok_available=grok_available,
            )
            history[agent] = payload
            previous = payload
            execution = await self.store.start_execution(
                agent_name=agent,
                correlation_id=correlation_id,
                token_id=token.id,
                input_hash=input_hash,
            )
            await self.store.finish_execution(
                execution,
                status="succeeded",
                decision=payload,
                provenance=meta["provenance"],
                model_name=meta["model_name"],
                prompt_tokens=meta["prompt_tokens"],
                completion_tokens=meta["completion_tokens"],
                cost_usd=meta["cost_usd"],
                cache_hit=meta["cache_hit"],
                used_fallback=meta["used_fallback"],
            )
            await self.publisher.publish(
                "mae.agent.decided",
                {
                    "agent": agent,
                    "token_id": str(token.id),
                    "decision": payload.get("decision"),
                    "used_fallback": meta["used_fallback"],
                    "cache_hit": meta["cache_hit"],
                },
                idempotency_key=f"mae.agent.decided:{agent}:{token.id}:{input_hash}",
                correlation_id=correlation_id,
            )

        from mtip.db.models.agents import DecisionCheckerReview
        from mtip.mae.decision_checker import challenge_handoff

        challenge = challenge_handoff(history, facts)
        self.session.add(
            DecisionCheckerReview(
                token_id=token.id,
                correlation_id=correlation_id,
                allow=bool(challenge["allow"]),
                reasons=list(challenge["reasons"]),
                evidence={
                    "decisions": {name: row.get("decision") for name, row in history.items()},
                    "independent": True,
                    "signed": False,
                },
                observed_at=utcnow(),
            )
        )
        proposal_created = False
        proposal_suspended = True
        executor = history.get("executor") or {}
        analyst = history.get("analyst") or {}
        grok_available = grok_available and self._grok_runtime_ok
        mode_row = await RmeStore(self.session).load_mode()
        operational_mode = mode_row.mode if mode_row is not None else "paper"
        emergency = operational_mode == "emergency_suspension"
        proposal_mode = "live" if operational_mode == "live" else "paper"
        if (
            grok_available
            and not emergency
            and executor.get("decision") == "propose"
            and (history.get("filter") or {}).get("decision") == "pass"
            and (history.get("risk") or {}).get("decision") == "approve"
            and challenge["allow"]
        ):
            score = analyst.get("score")
            proposal = await self.store.create_proposal(
                correlation_id=correlation_id,
                token_id=token.id,
                analyst_score=Decimal(str(score)) if score is not None else None,
                mode=proposal_mode,
            )
            proposal_created = True
            proposal_suspended = False
            await self.publisher.publish(
                "mae.proposal.created",
                {
                    "proposal_id": str(proposal.id),
                    "token_id": str(token.id),
                    "status": proposal.status,
                    "signed": False,
                },
                idempotency_key=f"mae.proposal.created:{token.id}:{input_hash}",
                correlation_id=correlation_id,
            )
        else:
            await self.publisher.publish(
                "mae.proposal.suspended",
                {
                    "token_id": str(token.id),
                    "reason": (
                        "emergency_suspension_blocks_new_entries"
                        if emergency
                        else (
                            "required_intelligence_or_risk_authorization_unavailable"
                            if not grok_available
                            else "deterministic_gates_blocked_proposal"
                        )
                    ),
                    "executor": executor.get("decision"),
                },
                idempotency_key=f"mae.proposal.suspended:{token.id}:{input_hash}",
                correlation_id=correlation_id,
            )

        await self.publisher.publish(
            "mae.handoff.completed",
            {
                "token_id": str(token.id),
                "decisions": {name: row.get("decision") for name, row in history.items()},
                "proposal_created": proposal_created,
            },
            idempotency_key=f"mae.handoff.completed:{token.id}:{input_hash}",
            correlation_id=correlation_id,
        )
        await record_audit_event(
            self.session,
            actor="mae",
            action="mae.handoff.completed",
            resource_type="token",
            resource_id=str(token.id),
            correlation_id=correlation_id,
            payload={
                "decisions": {name: row.get("decision") for name, row in history.items()},
                "proposal_created": proposal_created,
                "grok_available": grok_available,
            },
        )
        return {
            "skipped": False,
            "proposal_created": proposal_created,
            "proposal_suspended": proposal_suspended,
        }

    async def _run_agent(
        self,
        agent: str,
        *,
        facts: dict[str, Any],
        previous: dict[str, Any] | None,
        history: dict[str, dict[str, Any]],
        token_id: uuid.UUID,
        input_hash: str,
        grok_available: bool,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        grok_available = grok_available and self._grok_runtime_ok
        if not grok_available:
            payload = fallback_decision(agent, facts, previous, history)
            payload = apply_machine_gates(agent, payload, facts, history, grok_available=False)
            return payload, {
                "provenance": {
                    "source": "deterministic_fallback",
                    "fallback": True,
                    "grok_invoked": False,
                    "reason": (
                        "xai_api_key_unset"
                        if not self.settings.grok_configured
                        else "xai_unavailable"
                    ),
                    "permissions": sorted(AGENT_PERMISSIONS[agent]),
                },
                "model_name": None,
                "prompt_tokens": None,
                "completion_tokens": None,
                "cost_usd": None,
                "cache_hit": False,
                "used_fallback": True,
            }

        key = cache_key(agent, token_id, input_hash)
        cached = await self.store.cache_get(key)
        if cached is not None:
            payload = apply_machine_gates(
                agent, dict(cached.response), facts, history, grok_available=True
            )
            return payload, {
                "provenance": {
                    "source": "intelligence_cache",
                    "fallback": False,
                    "grok_invoked": False,
                    "cache_hit": True,
                    "model": cached.model_name,
                    "permissions": sorted(AGENT_PERMISSIONS[agent]),
                },
                "model_name": cached.model_name,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "cost_usd": None,
                "cache_hit": True,
                "used_fallback": False,
            }

        schema = AGENT_SCHEMAS[agent]
        model = (
            self.settings.xai_classifier_model
            if agent in CLASSIFIER_AGENTS
            else self.settings.xai_reasoning_model
        )
        user_payload = {
            "facts": facts,
            "previous": previous,
            "history": history,
            "permissions": sorted(AGENT_PERMISSIONS[agent]),
        }

        async def _tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
            if name != "get_verified_token_facts":
                return {"error": "unknown_tool"}
            requested = str(args.get("token_id") or "")
            if requested != str(token_id):
                return {"error": "token_mismatch"}
            return {"facts": facts}

        try:
            result = await self.grok.complete_agent(
                agent=agent,
                system_prompt=AGENT_PROMPTS[agent],
                user_payload=user_payload,
                schema=schema,
                model=model,
                fallback_model=self.settings.xai_fallback_model,
                tools=[VERIFIED_FACTS_TOOL],
                tool_handler=_tool,
            )
        except (GrokUnavailableError, GrokResponseError) as exc:
            logger.warning("mae_grok_failed", agent=agent, error=str(exc))
            self._grok_runtime_ok = False
            payload = fallback_decision(agent, facts, previous, history)
            payload = apply_machine_gates(agent, payload, facts, history, grok_available=False)
            return payload, {
                "provenance": {
                    "source": "deterministic_fallback",
                    "fallback": True,
                    "grok_invoked": True,
                    "reason": "xai_unavailable",
                    "error": str(exc)[:500],
                    "permissions": sorted(AGENT_PERMISSIONS[agent]),
                },
                "model_name": None,
                "prompt_tokens": None,
                "completion_tokens": None,
                "cost_usd": None,
                "cache_hit": False,
                "used_fallback": True,
            }

        payload = apply_machine_gates(
            agent, dict(result.payload), facts, history, grok_available=True
        )
        await self.store.cache_put(
            cache_key=key,
            agent_name=agent,
            token_id=token_id,
            input_hash=input_hash,
            model_name=result.usage.model,
            response=result.payload,
            ttl_seconds=self.settings.mae_cache_ttl_seconds,
        )
        return payload, {
            "provenance": {
                "source": "xai",
                "fallback": False,
                "grok_invoked": True,
                "model": result.usage.model,
                "request_id": result.usage.request_id,
                "fallback_model_used": result.usage.fallback_model_used,
                "tool_calls": result.usage.tool_calls,
                "permissions": sorted(AGENT_PERMISSIONS[agent]),
            },
            "model_name": result.usage.model,
            "prompt_tokens": result.usage.prompt_tokens,
            "completion_tokens": result.usage.completion_tokens,
            "cost_usd": result.usage.cost_usd,
            "cache_hit": False,
            "used_fallback": False,
        }

    def _assert_permissions(self, agent: str) -> None:
        granted = AGENT_PERMISSIONS[agent]
        if granted & FORBIDDEN_AGENT_PERMISSIONS:
            raise RuntimeError(f"{agent} has a forbidden permission")
        if agent == "executor" and "sign_transaction" in granted:
            raise RuntimeError("executor must never sign")

    async def _integrity(self) -> dict[str, Any]:
        state = await IntegrityStore(self.redis).load()
        if state is None:
            return {
                "market_data_reliable": False,
                "new_trades_eligible": False,
                "reasons": ["integrity status is unavailable"],
            }
        return state.as_dict()

    async def _touch_heartbeats(self, status: str, detail: dict[str, Any]) -> None:
        for agent in AGENTS:
            await self.store.upsert_heartbeat(agent, status, detail)
        await self.redis.set(
            "mtip:mae:heartbeat",
            utcnow().isoformat(),
            ttl_seconds=self.settings.mae_heartbeat_ttl_seconds,
        )
