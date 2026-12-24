"""Persist deployment controls, vault records, DLQ rows, and reconciliation runs."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.core.time import utcnow
from mtip.db.models.chains import Chain
from mtip.db.models.deployment import (
    DeadLetterRecord,
    DeploymentState,
    EncryptedSecret,
    ReconciliationRun,
    SecretRotationEvent,
)
from mtip.db.models.trading import TradingStrategy


class DeploymentStore:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def ensure_defaults(self) -> DeploymentState:
        row = await self.session.scalar(
            select(DeploymentState).where(DeploymentState.profile == "default")
        )
        if row is None:
            chains = (
                await self.session.scalars(select(Chain.slug).where(Chain.is_enabled.is_(True)))
            ).all()
            row = DeploymentState(
                profile="default",
                live_activation_confirmed=False,
                withdrawals_allowed=False,
                treasury_signing_allowed=False,
                treasury_separation_enforced=True,
                supported_chains=list(chains),
                last_readiness={},
            )
            self.session.add(row)
            await self.session.flush()
        return row

    async def enabled_chains(self) -> list[Chain]:
        rows = (await self.session.scalars(select(Chain).order_by(Chain.slug))).all()
        return list(rows)

    async def strategies(self) -> list[TradingStrategy]:
        rows = (
            await self.session.scalars(select(TradingStrategy).order_by(TradingStrategy.name))
        ).all()
        return list(rows)

    async def vault_records(self) -> list[EncryptedSecret]:
        rows = (
            await self.session.scalars(select(EncryptedSecret).order_by(EncryptedSecret.name))
        ).all()
        return list(rows)

    async def vault_record(self, name: str) -> EncryptedSecret | None:
        return await self.session.scalar(
            select(EncryptedSecret).where(EncryptedSecret.name == name)
        )

    async def rotation_events(self, limit: int = 20) -> list[SecretRotationEvent]:
        rows = (
            await self.session.scalars(
                select(SecretRotationEvent)
                .order_by(SecretRotationEvent.created_at.desc())
                .limit(limit)
            )
        ).all()
        return list(rows)

    async def pending_dlq(self, limit: int = 50) -> list[DeadLetterRecord]:
        rows = (
            await self.session.scalars(
                select(DeadLetterRecord)
                .where(DeadLetterRecord.status == "pending")
                .order_by(DeadLetterRecord.created_at.desc())
                .limit(limit)
            )
        ).all()
        return list(rows)

    async def dlq_by_id(self, record_id: uuid.UUID) -> DeadLetterRecord | None:
        return await self.session.get(DeadLetterRecord, record_id)

    async def upsert_dlq(
        self,
        *,
        event_type: str,
        idempotency_key: str,
        correlation_id: uuid.UUID | None,
        payload: dict[str, Any],
        reason: str,
    ) -> DeadLetterRecord:
        existing = await self.session.scalar(
            select(DeadLetterRecord).where(DeadLetterRecord.idempotency_key == idempotency_key)
        )
        if existing is not None:
            return existing
        row = DeadLetterRecord(
            event_type=event_type,
            idempotency_key=idempotency_key,
            correlation_id=correlation_id,
            payload=payload,
            reason=reason[:1024],
            status="pending",
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def latest_reconciliation(self) -> ReconciliationRun | None:
        return await self.session.scalar(
            select(ReconciliationRun).order_by(ReconciliationRun.ran_at.desc()).limit(1)
        )

    async def record_reconciliation(self, payload: dict[str, Any]) -> ReconciliationRun:
        row = ReconciliationRun(
            live_orders=int(payload.get("live_orders") or 0),
            receipts=int(payload.get("receipts") or 0),
            balanced=bool(payload.get("balanced")),
            mismatches=list(payload.get("mismatches") or []),
            note=str(payload.get("note") or "reconciliation recorded"),
            ran_at=utcnow(),
        )
        self.session.add(row)
        state = await self.ensure_defaults()
        state.last_reconciled_at = row.ran_at
        await self.session.flush()
        return row
