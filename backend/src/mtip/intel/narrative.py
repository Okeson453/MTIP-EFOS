"""NarrativeHunter and SocialAuthenticity over persisted MTIP evidence."""

from __future__ import annotations

from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.core.time import utcnow
from mtip.db.models.intel import NarrativeAssessment, SocialAuthenticityAssessment, SocialSignal
from mtip.db.models.market import Token, TokenLaunch, TokenPerformance
from mtip.db.models.mcie import TokenIntelligenceReport
from mtip.mcie.discovery import tag_narratives

RECENT_WINDOW = timedelta(hours=24)


def narrative_acceleration(recent: int, prior: int) -> Decimal | None:
    if prior <= 0:
        return None
    return (Decimal(recent) / Decimal(prior)).quantize(Decimal("0.000001"))


def narrative_saturation(tagged: int, universe: int) -> Decimal | None:
    if universe <= 0:
        return None
    return (Decimal(tagged) / Decimal(universe)).quantize(Decimal("0.000001"))


def authenticity_verdict(
    *,
    social_count: int,
    shared_url_tokens: int,
    volume_usd: Decimal | None,
    holder_count: int | None,
    wash_flag: bool,
) -> dict[str, Any]:
    """Distinguish missing social evidence from coordinated or artificial activity."""
    coordinated = shared_url_tokens >= 3
    artificial = bool(
        wash_flag
        or (
            volume_usd is not None
            and volume_usd >= Decimal("40000")
            and holder_count is not None
            and holder_count > 0
            and holder_count < 15
        )
    )
    if social_count <= 0 and not artificial:
        return {
            "verdict": "unverified",
            "confidence": None,
            "coordinated_promotion": False,
            "artificial_activity": False,
            "influencer_reliability": "unavailable",
            "reason": "social_signals_unavailable",
        }
    if coordinated or artificial:
        return {
            "verdict": "artificial",
            "confidence": Decimal("0.7000"),
            "coordinated_promotion": coordinated,
            "artificial_activity": artificial,
            "influencer_reliability": "unavailable",
            "reason": "coordinated_or_artificial_activity",
        }
    return {
        "verdict": "observed",
        "confidence": Decimal("0.5500"),
        "coordinated_promotion": False,
        "artificial_activity": False,
        "influencer_reliability": "unavailable",
        "reason": "attributable_social_listing_without_engagement_metrics",
    }


class NarrativeHunter:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def run_cycle(self) -> dict[str, Any]:
        now = utcnow()
        tokens = (
            await self.session.scalars(
                select(Token).order_by(Token.first_seen_at.desc()).limit(500)
            )
        ).all()
        launches = {
            row.token_id: row for row in (await self.session.scalars(select(TokenLaunch))).all()
        }
        signals_by_token: dict[UUID, list[SocialSignal]] = defaultdict(list)
        for signal in (await self.session.scalars(select(SocialSignal))).all():
            signals_by_token[signal.token_id].append(signal)
        tagged: dict[str, list[Token]] = defaultdict(list)
        for token in tokens:
            for narrative in tag_narratives(token.symbol, token.name):
                tagged[narrative].append(token)
        written = 0
        for narrative, members in tagged.items():
            recent = 0
            prior = 0
            social_recent = 0
            social_prior = 0
            social_seen = False
            platforms: set[str] = set()
            volume = Decimal("0")
            volume_known = False
            for token in members:
                for signal in signals_by_token.get(token.id, []):
                    social_seen = True
                    platforms.add(signal.platform)
                    if signal.observed_at >= now - RECENT_WINDOW:
                        social_recent += 1
                    elif signal.observed_at >= now - (RECENT_WINDOW * 2):
                        social_prior += 1
                launch = launches.get(token.id)
                stamp = None
                if launch is not None:
                    stamp = launch.launched_at or launch.created_at
                stamp = stamp or token.first_seen_at
                if stamp is not None:
                    if stamp >= now - RECENT_WINDOW:
                        recent += 1
                    elif stamp >= now - (RECENT_WINDOW * 2):
                        prior += 1
                perf = await self.session.scalar(
                    select(TokenPerformance)
                    .where(
                        TokenPerformance.token_id == token.id,
                        TokenPerformance.volume_60m_usd.is_not(None),
                    )
                    .order_by(TokenPerformance.observed_at.desc())
                    .limit(1)
                )
                if perf is not None and perf.volume_60m_usd is not None:
                    volume += Decimal(perf.volume_60m_usd)
                    volume_known = True
            existing = await self.session.scalar(
                select(NarrativeAssessment).where(NarrativeAssessment.narrative == narrative)
            )
            row = existing or NarrativeAssessment(narrative=narrative)
            row.token_count = len(members)
            row.recent_launch_count = recent
            row.prior_launch_count = prior
            row.acceleration_ratio = narrative_acceleration(recent, prior)
            row.saturation_ratio = narrative_saturation(len(members), len(tokens))
            row.volume_usd = volume if volume_known else None
            row.confidence = Decimal("0.6000") if members else None
            social_acceleration = (
                narrative_acceleration(social_recent, social_prior) if social_seen else None
            )
            row.evidence = {
                "source": "token_name_symbol_and_persisted_launches",
                "social_engagement": "unavailable",
                "social_listing_recent": social_recent if social_seen else None,
                "social_listing_prior": social_prior if social_seen else None,
                "social_acceleration_ratio": (
                    str(social_acceleration) if social_acceleration is not None else None
                ),
                "platforms": sorted(platforms),
                "cross_platform_listing": len(platforms) >= 2,
                "fabricated": False,
            }
            row.observed_at = now
            if existing is None:
                self.session.add(row)
            written += 1
        authenticity = await SocialAuthenticity(self.session).run_cycle(now=now)
        await self.session.flush()
        return {"narratives": written, "authenticity": authenticity, "observed_at": now.isoformat()}

    async def snapshot(self) -> dict[str, Any]:
        rows = (
            await self.session.scalars(
                select(NarrativeAssessment).order_by(NarrativeAssessment.token_count.desc())
            )
        ).all()
        return {
            "narratives": [
                {
                    "narrative": row.narrative,
                    "token_count": row.token_count,
                    "recent_launch_count": row.recent_launch_count,
                    "prior_launch_count": row.prior_launch_count,
                    "acceleration_ratio": (
                        str(row.acceleration_ratio) if row.acceleration_ratio is not None else None
                    ),
                    "social_acceleration_ratio": (row.evidence or {}).get(
                        "social_acceleration_ratio"
                    ),
                    "saturation_ratio": (
                        str(row.saturation_ratio) if row.saturation_ratio is not None else None
                    ),
                    "volume_usd": str(row.volume_usd) if row.volume_usd is not None else None,
                    "confidence": str(row.confidence) if row.confidence is not None else None,
                    "evidence": row.evidence,
                    "observed_at": row.observed_at.isoformat(),
                }
                for row in rows
            ],
            "empty_reason": None
            if rows
            else "No narrative assessments have been persisted from observed tokens yet.",
            "note": (
                "Narratives are tagged from persisted token names and symbols. "
                "Social acceleration uses first-seen attributable listings. "
                "Social engagement stays unavailable until an attributable feed exists."
            ),
        }


class SocialAuthenticity:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def run_cycle(self, *, now: Any | None = None) -> dict[str, Any]:
        observed = now or utcnow()
        signals = (await self.session.scalars(select(SocialSignal))).all()
        by_token: dict[UUID, list[SocialSignal]] = defaultdict(list)
        url_tokens: dict[str, set[UUID]] = defaultdict(set)
        for signal in signals:
            by_token[signal.token_id].append(signal)
            url_tokens[signal.url].add(signal.token_id)
        tokens = (await self.session.scalars(select(Token).limit(300))).all()
        written = 0
        artificial = 0
        unverified = 0
        for token in tokens:
            token_signals = by_token.get(token.id, [])
            shared = 0
            for signal in token_signals:
                shared = max(shared, len(url_tokens.get(signal.url, set())))
            report = await self.session.scalar(
                select(TokenIntelligenceReport).where(TokenIntelligenceReport.token_id == token.id)
            )
            holders = None
            wash = False
            volume = report.volume_60m_usd if report is not None else None
            if report is not None:
                holders_raw = (report.holder_distribution or {}).get("holder_count_observed")
                if isinstance(holders_raw, int):
                    holders = holders_raw
                wash_check = ((report.security_assessment or {}).get("checks") or {}).get(
                    "wash_trading"
                )
                if isinstance(wash_check, dict) and wash_check.get("passed") is False:
                    wash = True
            verdict = authenticity_verdict(
                social_count=len(token_signals),
                shared_url_tokens=shared,
                volume_usd=Decimal(volume) if volume is not None else None,
                holder_count=holders,
                wash_flag=wash,
            )
            existing = await self.session.scalar(
                select(SocialAuthenticityAssessment).where(
                    SocialAuthenticityAssessment.token_id == token.id
                )
            )
            row = existing or SocialAuthenticityAssessment(token_id=token.id)
            row.verdict = str(verdict["verdict"])
            row.confidence = verdict["confidence"]
            row.coordinated_promotion = bool(verdict["coordinated_promotion"])
            row.artificial_activity = bool(verdict["artificial_activity"])
            row.influencer_reliability = "unavailable"
            platforms = sorted({item.platform for item in token_signals})
            row.evidence = {
                "reason": verdict["reason"],
                "social_count": len(token_signals),
                "platforms": platforms,
                "cross_platform_listing": len(platforms) >= 2,
                "cross_platform_status": "observed" if platforms else "unavailable",
                "shared_url_tokens": shared,
                "influencer_reliability": "unavailable",
                "bot_detection": "unverified_no_social_account_feed",
                "fabricated": False,
            }
            row.observed_at = observed
            if existing is None:
                self.session.add(row)
            written += 1
            if row.verdict == "artificial":
                artificial += 1
            if row.verdict == "unverified":
                unverified += 1
        await self.session.flush()
        return {"assessed": written, "artificial": artificial, "unverified": unverified}

    async def snapshot(self) -> dict[str, Any]:
        rows = (
            await self.session.scalars(
                select(SocialAuthenticityAssessment).order_by(
                    SocialAuthenticityAssessment.observed_at.desc()
                )
            )
        ).all()
        signals = (await self.session.scalars(select(SocialSignal).limit(200))).all()
        return {
            "assessments": [
                {
                    "token_id": str(row.token_id),
                    "verdict": row.verdict,
                    "confidence": str(row.confidence) if row.confidence is not None else None,
                    "coordinated_promotion": row.coordinated_promotion,
                    "artificial_activity": row.artificial_activity,
                    "influencer_reliability": row.influencer_reliability,
                    "evidence": row.evidence,
                    "observed_at": row.observed_at.isoformat(),
                }
                for row in rows
            ],
            "signals": [
                {
                    "token_id": str(row.token_id),
                    "platform": row.platform,
                    "url": row.url,
                    "source": row.source,
                    "confidence": str(row.confidence),
                    "observed_at": row.observed_at.isoformat(),
                }
                for row in signals
            ],
            "empty_reason": None
            if rows
            else "No social authenticity assessments have been persisted yet.",
            "note": (
                "Social listings are timestamped and attributed to the provider that published "
                "them. Missing engagement metrics stay unavailable. Influencer reliability is "
                "unavailable without an attributable account feed."
            ),
        }
