"""One AAL cycle: evaluate rules, persist alerts, dispatch, and report."""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.aal.persist import AalStore
from mtip.aal.reports import (
    build_daily_performance,
    build_weekly_strategy,
    daily_period,
    weekly_period,
)
from mtip.aal.rules import AlertCandidate, evaluate_rules
from mtip.aal.telegram import TelegramSender
from mtip.aal.types import AAL_NOTE, HEALTH_KEY, HEARTBEAT_KEY, OPEN_STATUSES
from mtip.cache.redis import RedisClient
from mtip.config import Settings
from mtip.core.time import utcnow
from mtip.db.models.audit import Notification
from mtip.ingestion.publisher import IngestionPublisher
from mtip.logging import get_logger
from mtip.security.audit import record_audit_event
from mtip.tae.engine import TaeEngine

logger = get_logger(__name__)


class AalEngine:
    def __init__(
        self,
        settings: Settings,
        session: AsyncSession,
        publisher: IngestionPublisher,
        redis: RedisClient,
        telegram: TelegramSender | None = None,
    ) -> None:
        self.settings = settings
        self.session = session
        self.publisher = publisher
        self.redis = redis
        self.store = AalStore(session)
        self.telegram = telegram or TelegramSender(settings)

    async def run_cycle(self) -> dict[str, Any]:
        candidates, health = await evaluate_rules(self.session, self.redis, self.settings)
        raised = 0
        resolved = 0
        active_keys = {item.dedupe_key for item in candidates}
        for candidate in candidates:
            created = await self._raise(candidate)
            if created:
                raised += 1
        resolved += await self._auto_resolve_cleared(active_keys)
        dispatched = await self._dispatch_telegram()
        reports = await self._generate_reports()
        await self.session.commit()
        await self.redis.set(
            HEARTBEAT_KEY, "ok", ttl_seconds=self.settings.aal_heartbeat_ttl_seconds
        )
        counts = await self.store.alert_counts()
        summary = {
            "phase": 12,
            "raised": raised,
            "resolved": resolved,
            "telegram": self.telegram.status_payload(),
            "dispatched": dispatched,
            "reports": reports,
            "health": health,
            "counts": counts,
            "note": AAL_NOTE,
        }
        await self.redis.set(
            HEALTH_KEY,
            json.dumps({"health": health, "counts": counts}, default=str),
            ttl_seconds=self.settings.aal_heartbeat_ttl_seconds,
        )
        await self.publisher.publish(
            "aal.cycle.completed",
            {"raised": raised, "open": counts["open"], "health": health["status"]},
            idempotency_key=f"aal.cycle.completed:{utcnow().strftime('%Y%m%d%H%M')}",
            correlation_id=uuid.uuid4(),
        )
        logger.info(
            "aal_cycle_complete",
            raised=raised,
            open_alerts=counts["open"],
            health=health["status"],
        )
        return summary

    async def _raise(self, candidate: AlertCandidate) -> bool:
        await self.session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:dedupe_key))"),
            {"dedupe_key": candidate.dedupe_key},
        )
        existing = await self.store.alert_by_dedupe(candidate.dedupe_key)
        if existing is not None and existing.status in OPEN_STATUSES:
            return False
        now = utcnow()
        if existing is None:
            alert = Notification(
                channel="dashboard",
                severity=candidate.severity,
                title=candidate.title[:255],
                body=candidate.body[:4096],
                status="delivered",
                delivered_at=now,
                category=candidate.category,
                dedupe_key=candidate.dedupe_key,
                source=candidate.source,
                result_label=candidate.result_label,
            )
            try:
                async with self.session.begin_nested():
                    self.session.add(alert)
                    await self.session.flush()
            except IntegrityError:
                if alert in self.session:
                    self.session.expunge(alert)
                existing = await self.store.alert_by_dedupe(candidate.dedupe_key)
                if existing is None:
                    raise
                if existing.status in OPEN_STATUSES:
                    return False
                alert = existing
                self._reopen_alert(alert, candidate, now)
                await self.session.flush()
        else:
            alert = existing
            self._reopen_alert(alert, candidate, now)
            await self.session.flush()
        await self.store.record_event(
            category=candidate.category,
            severity=candidate.severity,
            source=candidate.source,
            title=candidate.title,
            body=candidate.body,
            alert_id=alert.id,
            result_label=candidate.result_label,
            payload=candidate.payload,
        )
        await self.store.record_attempt(
            notification_id=alert.id,
            channel="dashboard",
            status="sent",
            attempt_no=1,
            error=None,
            provider_message_id=f"dashboard:{alert.id}",
        )
        await self.store.record_attempt(
            notification_id=alert.id,
            channel="websocket",
            status="sent",
            attempt_no=1,
            error=None,
            provider_message_id=f"websocket:{alert.id}",
        )
        return True

    def _reopen_alert(self, alert: Notification, candidate: AlertCandidate, now: datetime) -> None:
        alert.severity = candidate.severity
        alert.title = candidate.title[:255]
        alert.body = candidate.body[:4096]
        alert.status = "delivered"
        alert.delivered_at = now
        alert.resolved_at = None
        alert.acknowledged_at = None
        alert.acknowledged_by = None
        alert.category = candidate.category
        alert.source = candidate.source
        alert.result_label = candidate.result_label

    async def _auto_resolve_cleared(self, active_keys: set[str]) -> int:
        resolved = 0
        open_alerts = await self.store.open_alerts(limit=200)
        for alert in open_alerts:
            key = alert.dedupe_key or ""
            if not key.startswith(
                ("system.heartbeat.", "agent.grok.", "agent.fallback.", "risk.emergency_")
            ):
                continue
            if key in active_keys:
                continue
            alert.status = "resolved"
            alert.resolved_at = utcnow()
            await self.store.record_event(
                category=alert.category,
                severity="info",
                source=alert.source,
                title=f"Resolved: {alert.title}",
                body="The originating condition cleared.",
                alert_id=alert.id,
                result_label=alert.result_label,
                payload={"dedupe_key": key, "auto_resolved": True},
            )
            resolved += 1
        return resolved

    async def _dispatch_telegram(self) -> dict[str, int]:
        sent = 0
        failed = 0
        unconfigured = 0
        skipped = 0
        open_alerts = await self.store.open_alerts(limit=100)
        for alert in open_alerts:
            if await self.store.telegram_sent(alert.id):
                skipped += 1
                continue
            attempts = await self.store.telegram_attempt_count(alert.id)
            if not self.telegram.configured:
                if not await self.store.has_unconfigured_telegram(alert.id):
                    await self.store.record_attempt(
                        notification_id=alert.id,
                        channel="telegram",
                        status="unconfigured",
                        attempt_no=attempts + 1,
                        error="telegram_unconfigured",
                        provider_message_id=None,
                    )
                unconfigured += 1
                continue
            if attempts >= self.settings.aal_telegram_max_attempts:
                skipped += 1
                continue
            result = await self.telegram.send(f"[{alert.severity}] {alert.title}\n{alert.body}")
            if result.sent and result.provider_message_id:
                await self.store.record_attempt(
                    notification_id=alert.id,
                    channel="telegram",
                    status="sent",
                    attempt_no=attempts + 1,
                    error=None,
                    provider_message_id=result.provider_message_id,
                )
                sent += 1
            else:
                status = "unconfigured" if result.status == "unconfigured" else "failed"
                await self.store.record_attempt(
                    notification_id=alert.id,
                    channel="telegram",
                    status=status,
                    attempt_no=attempts + 1,
                    error=result.error,
                    provider_message_id=None,
                )
                if status == "failed":
                    failed += 1
                    alert.status = "failed" if alert.status == "pending" else alert.status
                else:
                    unconfigured += 1
        return {
            "sent": sent,
            "failed": failed,
            "unconfigured": unconfigured,
            "skipped": skipped,
        }

    async def _generate_reports(self) -> dict[str, str]:
        tae = TaeEngine(self.settings, self.session, self.publisher, self.redis)
        daily_start, daily_end = daily_period()
        weekly_start, weekly_end = weekly_period()
        daily = await build_daily_performance(tae)
        weekly = await build_weekly_strategy(tae)
        await self.store.upsert_report(
            kind="daily_performance",
            period_start=daily_start,
            period_end=daily_end,
            sample_state=str(daily["sample_state"]),
            payload=daily,
        )
        await self.store.upsert_report(
            kind="weekly_strategy",
            period_start=weekly_start,
            period_end=weekly_end,
            sample_state=str(weekly["sample_state"]),
            payload=weekly,
        )
        return {
            "daily_performance": str(daily["sample_state"]),
            "weekly_strategy": str(weekly["sample_state"]),
        }

    async def acknowledge(self, alert: Notification, actor: str) -> Notification:
        if alert.status == "resolved":
            return alert
        alert.status = "acknowledged"
        alert.acknowledged_at = utcnow()
        alert.acknowledged_by = actor
        await record_audit_event(
            self.session,
            actor=actor,
            action="aal.alert_acknowledged",
            resource_type="notification",
            resource_id=str(alert.id),
            payload={"dedupe_key": alert.dedupe_key, "severity": alert.severity},
        )
        await self.store.record_event(
            category=alert.category,
            severity=alert.severity,
            source="aal",
            title=f"Acknowledged: {alert.title}",
            body=f"{actor} acknowledged the alert.",
            alert_id=alert.id,
            result_label=alert.result_label,
            payload={"actor": actor},
        )
        await self.session.flush()
        return alert

    async def resolve(self, alert: Notification, actor: str) -> Notification:
        alert.status = "resolved"
        alert.resolved_at = utcnow()
        if alert.acknowledged_at is None:
            alert.acknowledged_at = alert.resolved_at
            alert.acknowledged_by = actor
        await record_audit_event(
            self.session,
            actor=actor,
            action="aal.alert_resolved",
            resource_type="notification",
            resource_id=str(alert.id),
            payload={"dedupe_key": alert.dedupe_key, "severity": alert.severity},
        )
        await self.store.record_event(
            category=alert.category,
            severity="info",
            source="aal",
            title=f"Resolved: {alert.title}",
            body=f"{actor} resolved the alert.",
            alert_id=alert.id,
            result_label=alert.result_label,
            payload={"actor": actor},
        )
        await self.session.flush()
        return alert
