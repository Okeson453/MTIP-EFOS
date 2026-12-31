"""Persist versioned specialist outputs, health, and ranking history."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.core.time import utcnow
from mtip.db.models.specialists import (
    OpportunityRankingHistory,
    SpecialistHealth,
    SpecialistOutput,
    TokenLifecycleTransition,
)
from mtip.intel.contract import CONTRACT_VERSION, SPECIALISTS


def _confidence(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


class SpecialistStore:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def upsert_output(self, payload: dict[str, Any]) -> SpecialistOutput:
        token_id = None
        raw_token = payload.get("token_id")
        if isinstance(raw_token, str) and raw_token:
            token_id = uuid.UUID(raw_token)
        scope_key = str(token_id) if token_id is not None else "platform"
        existing = await self.session.scalar(
            select(SpecialistOutput).where(
                SpecialistOutput.component == payload["component"],
                SpecialistOutput.scope_key == scope_key,
                SpecialistOutput.contract_version == payload["contract_version"],
            )
        )
        row = existing or SpecialistOutput(
            component=str(payload["component"]),
            contract_version=str(payload["contract_version"]),
            scope_key=scope_key,
        )
        row.token_id = token_id
        row.chain_slug = payload.get("chain")
        row.result = dict(payload.get("result") or {})
        row.confidence = _confidence(payload.get("confidence"))
        row.data_freshness = str(payload.get("data_freshness") or "unverified")
        row.evidence = dict(payload.get("evidence") or {})
        row.warnings = list(payload.get("warnings") or [])
        row.recommended_next_action = str(payload.get("recommended_next_action") or "observe")
        row.authorizes_trade = False
        event_ts = payload.get("event_timestamp")
        row.event_timestamp = (
            datetime.fromisoformat(event_ts) if isinstance(event_ts, str) else None
        )
        processed = payload.get("processed_at")
        row.processed_at = (
            datetime.fromisoformat(processed) if isinstance(processed, str) else utcnow()
        )
        if existing is None:
            self.session.add(row)
        await self.session.flush()
        return row

    async def record_health(
        self,
        component: str,
        *,
        status: str,
        latency_ms: int | None,
        input_events: int,
        output_events: int,
        error: str | None,
        retried: bool,
        freshness: str,
    ) -> SpecialistHealth:
        existing = await self.session.scalar(
            select(SpecialistHealth).where(SpecialistHealth.component == component)
        )
        row = existing or SpecialistHealth(component=component)
        if existing is None:
            self.session.add(row)
        if row.suspended and status != "suspended":
            status = "suspended"
        row.status = status
        row.latency_ms = latency_ms
        row.input_events = int(row.input_events or 0) + input_events
        row.output_events = int(row.output_events or 0) + output_events
        if error:
            row.error_count = int(row.error_count or 0) + 1
            row.last_error = error[:256]
        else:
            row.last_success_at = utcnow()
            row.last_error = None
            row.data_freshness = freshness
        if retried:
            row.retry_count = int(row.retry_count or 0) + 1
        await self.session.flush()
        return row

    async def set_suspended(self, component: str, suspended: bool) -> SpecialistHealth:
        if component not in SPECIALISTS:
            raise ValueError(f"unknown specialist {component}")
        existing = await self.session.scalar(
            select(SpecialistHealth).where(SpecialistHealth.component == component)
        )
        row = existing or SpecialistHealth(component=component)
        row.suspended = suspended
        row.status = "suspended" if suspended else "idle"
        if existing is None:
            self.session.add(row)
        await self.session.flush()
        return row

    async def record_transition(
        self,
        *,
        token_id: uuid.UUID,
        from_stage: str | None,
        to_stage: str,
        evidence: dict[str, Any],
    ) -> None:
        if from_stage == to_stage:
            return
        self.session.add(
            TokenLifecycleTransition(
                token_id=token_id,
                from_stage=from_stage,
                to_stage=to_stage,
                evidence=evidence,
                observed_at=utcnow(),
            )
        )

    async def record_ranking_history(
        self,
        *,
        token_id: uuid.UUID,
        rank: int,
        score: Decimal | None,
        status: str,
        explanation: dict[str, Any],
    ) -> None:
        self.session.add(
            OpportunityRankingHistory(
                token_id=token_id,
                rank=rank,
                score=score,
                status=status,
                explanation=explanation,
                observed_at=utcnow(),
            )
        )

    async def purge_expired(self, *, retention_days: int) -> int:
        cutoff = utcnow() - timedelta(days=retention_days)
        result = await self.session.execute(
            delete(OpportunityRankingHistory).where(OpportunityRankingHistory.observed_at < cutoff)
        )
        transitions = await self.session.execute(
            delete(TokenLifecycleTransition).where(TokenLifecycleTransition.observed_at < cutoff)
        )
        return int(getattr(result, "rowcount", 0) or 0) + int(
            getattr(transitions, "rowcount", 0) or 0
        )

    async def health_snapshot(self) -> list[dict[str, Any]]:
        rows = (await self.session.scalars(select(SpecialistHealth))).all()
        by_name = {row.component: row for row in rows}
        payload = []
        for name in SPECIALISTS:
            row = by_name.get(name)
            payload.append(
                {
                    "component": name,
                    "status": row.status if row is not None else "idle",
                    "suspended": bool(row.suspended) if row is not None else False,
                    "input_events": row.input_events if row is not None else 0,
                    "output_events": row.output_events if row is not None else 0,
                    "error_count": row.error_count if row is not None else 0,
                    "error_rate": (
                        str(
                            (Decimal(row.error_count) / Decimal(max(row.input_events, 1))).quantize(
                                Decimal("0.0001")
                            )
                        )
                        if row is not None
                        else "0"
                    ),
                    "retry_count": row.retry_count if row is not None else 0,
                    "latency_ms": row.latency_ms if row is not None else None,
                    "data_freshness": row.data_freshness if row is not None else "unverified",
                    "last_success_at": (
                        row.last_success_at.isoformat()
                        if row is not None and row.last_success_at is not None
                        else None
                    ),
                    "last_error": row.last_error if row is not None else None,
                    "contract_version": CONTRACT_VERSION,
                }
            )
        return payload
