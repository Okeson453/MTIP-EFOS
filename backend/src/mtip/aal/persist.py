"""Persist AAL alerts, events, delivery attempts, and reports."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.core.time import utcnow
from mtip.db.models.alerts import AalDeliveryAttempt, AalEvent, AalReport
from mtip.db.models.audit import Notification


class AalStore:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def alert_by_dedupe(self, dedupe_key: str) -> Notification | None:
        row = await self.session.scalar(
            select(Notification).where(Notification.dedupe_key == dedupe_key)
        )
        return row if isinstance(row, Notification) else None

    async def list_alerts(
        self,
        *,
        limit: int = 50,
        status: str | None = None,
        category: str | None = None,
        open_only: bool = False,
    ) -> list[Notification]:
        stmt = select(Notification).order_by(Notification.created_at.desc()).limit(limit)
        if status:
            stmt = stmt.where(Notification.status == status)
        elif open_only:
            stmt = stmt.where(Notification.status != "resolved")
        if category:
            stmt = stmt.where(Notification.category == category)
        return list((await self.session.scalars(stmt)).all())

    async def open_alerts(self, *, limit: int = 100) -> list[Notification]:
        rows = await self.session.scalars(
            select(Notification)
            .where(Notification.status != "resolved")
            .order_by(Notification.created_at.desc())
            .limit(limit)
        )
        return list(rows.all())

    async def alert_counts(self) -> dict[str, int]:
        row = (
            await self.session.execute(
                select(
                    func.count().label("total"),
                    func.count().filter(Notification.status != "resolved").label("open"),
                    func.count()
                    .filter(
                        Notification.status != "resolved",
                        Notification.severity == "critical",
                    )
                    .label("critical"),
                    func.count()
                    .filter(
                        Notification.status != "resolved",
                        Notification.severity == "warning",
                    )
                    .label("warning"),
                    func.count()
                    .filter(Notification.status.in_(("pending", "delivered", "failed")))
                    .label("unacked"),
                ).select_from(Notification)
            )
        ).one()
        total = row.total
        open_count = row.open
        critical = row.critical
        warning = row.warning
        unacked = row.unacked
        return {
            "total": int(total or 0),
            "open": int(open_count or 0),
            "critical": int(critical or 0),
            "warning": int(warning or 0),
            "unacknowledged": int(unacked or 0),
        }

    async def record_event(
        self,
        *,
        category: str,
        severity: str,
        source: str,
        title: str,
        body: str,
        alert_id: uuid.UUID | None,
        result_label: str | None,
        payload: dict[str, Any],
        correlation_id: uuid.UUID | None = None,
    ) -> AalEvent:
        event = AalEvent(
            occurred_at=utcnow(),
            category=category,
            severity=severity,
            source=source,
            title=title,
            body=body,
            alert_id=alert_id,
            result_label=result_label,
            payload=payload,
            correlation_id=correlation_id,
        )
        self.session.add(event)
        await self.session.flush()
        return event

    async def list_events(self, *, limit: int = 50) -> list[AalEvent]:
        rows = await self.session.scalars(
            select(AalEvent).order_by(AalEvent.occurred_at.desc()).limit(limit)
        )
        return list(rows.all())

    async def record_attempt(
        self,
        *,
        notification_id: uuid.UUID,
        channel: str,
        status: str,
        attempt_no: int,
        error: str | None,
        provider_message_id: str | None,
    ) -> AalDeliveryAttempt:
        row = AalDeliveryAttempt(
            notification_id=notification_id,
            channel=channel,
            status=status,
            attempt_no=attempt_no,
            error=error,
            provider_message_id=provider_message_id,
            attempted_at=utcnow(),
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def attempts_for(self, notification_id: uuid.UUID) -> list[AalDeliveryAttempt]:
        rows = await self.session.scalars(
            select(AalDeliveryAttempt)
            .where(AalDeliveryAttempt.notification_id == notification_id)
            .order_by(AalDeliveryAttempt.attempted_at.desc())
        )
        return list(rows.all())

    async def telegram_attempt_count(self, notification_id: uuid.UUID) -> int:
        count = await self.session.scalar(
            select(func.count())
            .select_from(AalDeliveryAttempt)
            .where(
                AalDeliveryAttempt.notification_id == notification_id,
                AalDeliveryAttempt.channel == "telegram",
            )
        )
        return int(count or 0)

    async def has_unconfigured_telegram(self, notification_id: uuid.UUID) -> bool:
        row = await self.session.scalar(
            select(AalDeliveryAttempt.id).where(
                AalDeliveryAttempt.notification_id == notification_id,
                AalDeliveryAttempt.channel == "telegram",
                AalDeliveryAttempt.status == "unconfigured",
            )
        )
        return row is not None

    async def telegram_sent(self, notification_id: uuid.UUID) -> bool:
        row = await self.session.scalar(
            select(AalDeliveryAttempt.id).where(
                AalDeliveryAttempt.notification_id == notification_id,
                AalDeliveryAttempt.channel == "telegram",
                AalDeliveryAttempt.status == "sent",
                AalDeliveryAttempt.provider_message_id.is_not(None),
            )
        )
        return row is not None

    async def latest_telegram_attempts(self, *, limit: int = 20) -> list[AalDeliveryAttempt]:
        rows = await self.session.scalars(
            select(AalDeliveryAttempt)
            .where(AalDeliveryAttempt.channel == "telegram")
            .order_by(AalDeliveryAttempt.attempted_at.desc())
            .limit(limit)
        )
        return list(rows.all())

    async def report_for(self, kind: str, period_start: datetime) -> AalReport | None:
        row = await self.session.scalar(
            select(AalReport).where(
                AalReport.kind == kind,
                AalReport.period_start == period_start,
            )
        )
        return row if isinstance(row, AalReport) else None

    async def upsert_report(
        self,
        *,
        kind: str,
        period_start: datetime,
        period_end: datetime,
        sample_state: str,
        payload: dict[str, Any],
    ) -> AalReport:
        existing = await self.report_for(kind, period_start)
        generated_at = utcnow()
        if existing is None:
            existing = AalReport(
                kind=kind,
                period_start=period_start,
                period_end=period_end,
                sample_state=sample_state,
                payload=payload,
                generated_at=generated_at,
            )
            self.session.add(existing)
        else:
            existing.period_end = period_end
            existing.sample_state = sample_state
            existing.payload = payload
            existing.generated_at = generated_at
        await self.session.flush()
        return existing

    async def list_reports(self, *, kind: str | None = None, limit: int = 20) -> list[AalReport]:
        stmt = select(AalReport).order_by(AalReport.period_start.desc()).limit(limit)
        if kind:
            stmt = stmt.where(AalReport.kind == kind)
        return list((await self.session.scalars(stmt)).all())
