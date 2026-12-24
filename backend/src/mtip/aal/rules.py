"""Evaluate persisted ledgers into AAL alert candidates."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.aal.monitor import collect_health
from mtip.cache.redis import RedisClient
from mtip.config import Settings
from mtip.db.models.agents import AgentExecution, AgentHeartbeat
from mtip.db.models.execution import ExecutionAttempt
from mtip.db.models.market import Token
from mtip.db.models.mcie import TokenIntelligenceReport
from mtip.db.models.risk import OperationalModeState, RiskAssessment, SigningAttempt
from mtip.db.models.trading import Order


@dataclass(frozen=True, slots=True)
class AlertCandidate:
    dedupe_key: str
    category: str
    severity: str
    source: str
    title: str
    body: str
    result_label: str | None
    payload: dict[str, Any]
    auto_resolve: bool = False


def _check_failed(assessment: dict[str, Any], name: str) -> bool:
    checks = assessment.get("checks")
    if not isinstance(checks, dict):
        return False
    check = checks.get(name)
    if not isinstance(check, dict):
        return False
    return check.get("passed") is False


def _rugged(report: TokenIntelligenceReport) -> bool:
    developer = report.developer_reputation or {}
    evidence = developer.get("evidence") if isinstance(developer, dict) else None
    if isinstance(evidence, dict) and evidence.get("rugcheck_rugged") is True:
        return True
    assessment = report.security_assessment or {}
    return _check_failed(assessment, "developer_history") and "rug" in str(developer).lower()


async def evaluate_rules(
    session: AsyncSession,
    redis: RedisClient,
    settings: Settings,
) -> tuple[list[AlertCandidate], dict[str, Any]]:
    health = await collect_health(redis, settings)
    candidates: list[AlertCandidate] = []

    for worker in health["workers"]:
        name = str(worker["name"])
        if worker["status"] != "stale" or not worker["required"]:
            continue
        severity = "critical" if name in {"rme", "mae", "mle", "mcie", "ingestion"} else "warning"
        category = "agent" if name == "mae" else "system"
        if name == "mcie":
            category = "security"
        candidates.append(
            AlertCandidate(
                dedupe_key=f"system.heartbeat.{name}",
                category=category,
                severity=severity,
                source=name,
                title=f"{name.upper()} heartbeat stale",
                body=(
                    f"The {name} worker heartbeat is stale. "
                    "System outages must not silently leave the portfolio unmanaged."
                ),
                result_label=None,
                payload={"worker": name, "status": "stale"},
            )
        )

    if not settings.grok_configured:
        candidates.append(
            AlertCandidate(
                dedupe_key="agent.grok.degraded",
                category="agent",
                severity="warning",
                source="mae",
                title="Grok degraded or unconfigured",
                body=(
                    "XAI credentials are absent. MAE continues monitoring and "
                    "new proposals stay suspended. Fallback is never treated as Grok."
                ),
                result_label=None,
                payload={"grok_configured": False},
            )
        )

    reports = (
        await session.execute(
            select(TokenIntelligenceReport, Token.address, Token.symbol)
            .join(Token, Token.id == TokenIntelligenceReport.token_id)
            .order_by(TokenIntelligenceReport.assessed_at.desc())
            .limit(80)
        )
    ).all()
    for report, address, symbol in reports:
        label = symbol or address
        if _check_failed(report.security_assessment or {}, "honeypot"):
            candidates.append(
                AlertCandidate(
                    dedupe_key=f"security.honeypot.{report.token_id}",
                    category="security",
                    severity="critical",
                    source="mcie",
                    title=f"Honeypot flag on {label}",
                    body=(
                        "MCIE sellability/honeypot verification failed. "
                        "Unverified tokens are never treated as safe."
                    ),
                    result_label=None,
                    payload={
                        "token_id": str(report.token_id),
                        "address": address,
                        "verdict": report.verdict,
                    },
                )
            )
        if _rugged(report):
            candidates.append(
                AlertCandidate(
                    dedupe_key=f"security.rug.{report.token_id}",
                    category="security",
                    severity="critical",
                    source="mcie",
                    title=f"Rug flag on {label}",
                    body="MCIE or RugCheck marked this token as rugged or malicious.",
                    result_label=None,
                    payload={
                        "token_id": str(report.token_id),
                        "address": address,
                        "verdict": report.verdict,
                    },
                )
            )

    failed_orders = (
        await session.scalars(
            select(Order)
            .where(Order.status == "failed")
            .order_by(Order.updated_at.desc())
            .limit(20)
        )
    ).all()
    for order in failed_orders:
        candidates.append(
            AlertCandidate(
                dedupe_key=f"trading.order_failed.{order.id}",
                category="trading",
                severity="warning",
                source="mle",
                title=f"{order.result_label} order failed",
                body=order.failure_reason or "Order failed without a fabricated fill.",
                result_label=order.result_label,
                payload={
                    "order_id": str(order.id),
                    "mode": order.mode,
                    "result_label": order.result_label,
                },
            )
        )
        if order.slippage_bps is not None and order.slippage_bps > settings.max_slippage_bps:
            candidates.append(
                AlertCandidate(
                    dedupe_key=f"trading.slippage.{order.id}",
                    category="trading",
                    severity="warning",
                    source="mle",
                    title=f"{order.result_label} slippage breach",
                    body=(
                        f"Observed slippage {order.slippage_bps} bps exceeded "
                        f"the {settings.max_slippage_bps} bps limit."
                    ),
                    result_label=order.result_label,
                    payload={"order_id": str(order.id), "slippage_bps": order.slippage_bps},
                )
            )

    attempts = (
        await session.scalars(
            select(ExecutionAttempt)
            .where(ExecutionAttempt.status.in_(("failed", "blocked")))
            .order_by(ExecutionAttempt.created_at.desc())
            .limit(30)
        )
    ).all()
    for attempt in attempts:
        category = (
            "transaction"
            if attempt.stage
            in {
                "sign",
                "broadcast",
                "confirm",
                "recover",
            }
            else "trading"
        )
        candidates.append(
            AlertCandidate(
                dedupe_key=f"{category}.attempt.{attempt.id}",
                category=category,
                severity="critical" if attempt.status == "failed" else "warning",
                source="mle",
                title=f"{attempt.stage} {attempt.status}",
                body=attempt.reason or f"Execution {attempt.stage} {attempt.status}.",
                result_label=attempt.result_label,
                payload={
                    "attempt_id": str(attempt.id),
                    "stage": attempt.stage,
                    "status": attempt.status,
                    "broadcast": attempt.broadcast,
                },
            )
        )

    failed_agents = (
        await session.scalars(
            select(AgentExecution)
            .where(AgentExecution.status == "failed")
            .order_by(AgentExecution.created_at.desc())
            .limit(20)
        )
    ).all()
    for execution in failed_agents:
        candidates.append(
            AlertCandidate(
                dedupe_key=f"agent.execution.{execution.id}",
                category="agent",
                severity="warning",
                source="mae",
                title=f"{execution.agent_name} execution failed",
                body=execution.error or "Agent execution failed. Placeholder output is not used.",
                result_label=None,
                payload={
                    "execution_id": str(execution.id),
                    "agent_name": execution.agent_name,
                    "used_fallback": execution.used_fallback,
                },
            )
        )

    heartbeats = (await session.scalars(select(AgentHeartbeat))).all()
    for heartbeat in heartbeats:
        if heartbeat.status in {"failed", "error", "stale"}:
            candidates.append(
                AlertCandidate(
                    dedupe_key=f"agent.heartbeat.{heartbeat.agent_name}",
                    category="agent",
                    severity="critical",
                    source="mae",
                    title=f"{heartbeat.agent_name} agent unhealthy",
                    body=f"Agent heartbeat status is {heartbeat.status}.",
                    result_label=None,
                    payload={"agent_name": heartbeat.agent_name, "status": heartbeat.status},
                )
            )

    mode_row = await session.scalar(
        select(OperationalModeState).where(OperationalModeState.profile == "default")
    )
    if mode_row is not None:
        if mode_row.mode == "emergency_suspension":
            candidates.append(
                AlertCandidate(
                    dedupe_key="risk.emergency_suspension",
                    category="risk",
                    severity="critical",
                    source="rme",
                    title="Emergency suspension active",
                    body=mode_row.reason
                    or "Emergency suspension halted new entries. Audit trail is preserved.",
                    result_label=None,
                    payload={"mode": mode_row.mode, "policy": mode_row.emergency_policy},
                )
            )
        elif mode_row.previous_mode and mode_row.previous_mode != mode_row.mode:
            candidates.append(
                AlertCandidate(
                    dedupe_key=f"risk.mode.{mode_row.mode}.{mode_row.previous_mode}",
                    category="risk",
                    severity="warning",
                    source="rme",
                    title=f"Operational mode changed to {mode_row.mode}",
                    body=f"Mode changed from {mode_row.previous_mode} to {mode_row.mode}.",
                    result_label=None,
                    payload={"mode": mode_row.mode, "previous_mode": mode_row.previous_mode},
                )
            )

    assessments = (
        await session.scalars(
            select(RiskAssessment)
            .where(RiskAssessment.decision.in_(("reject", "suspend")))
            .order_by(RiskAssessment.assessed_at.desc())
            .limit(20)
        )
    ).all()
    for assessment in assessments:
        candidates.append(
            AlertCandidate(
                dedupe_key=f"risk.assessment.{assessment.id}",
                category="risk",
                severity="critical" if assessment.decision == "suspend" else "warning",
                source="rme",
                title=f"RME {assessment.decision}",
                body="Deterministic risk limits blocked or suspended the proposal.",
                result_label=None,
                payload={
                    "assessment_id": str(assessment.id),
                    "decision": assessment.decision,
                    "phase": assessment.phase,
                    "reasons": assessment.reasons,
                },
            )
        )

    signing = (
        await session.scalars(
            select(SigningAttempt)
            .where(SigningAttempt.status.in_(("rejected", "failed")))
            .order_by(SigningAttempt.created_at.desc())
            .limit(20)
        )
    ).all()
    for signing_attempt in signing:
        candidates.append(
            AlertCandidate(
                dedupe_key=f"security.signer.{signing_attempt.id}",
                category="security",
                severity="critical",
                source="signer",
                title=f"Signer {signing_attempt.status}",
                body=signing_attempt.reason or "Isolated signer blocked or failed the request.",
                result_label=None,
                payload={
                    "signing_attempt_id": str(signing_attempt.id),
                    "status": signing_attempt.status,
                    "broadcast": signing_attempt.broadcast,
                },
            )
        )

    return candidates, health
