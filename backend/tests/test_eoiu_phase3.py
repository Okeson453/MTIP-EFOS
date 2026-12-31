"""EOIU Phase 3 narrative and social authenticity rules."""

from __future__ import annotations

from decimal import Decimal

from mtip.intel.narrative import authenticity_verdict, narrative_acceleration, narrative_saturation
from mtip.intel.social import extract_social_listings


def test_extract_social_listings_keeps_only_attributable_http_links() -> None:
    listings = extract_social_listings(
        {
            "info": {
                "socials": [
                    {"type": "twitter", "url": "https://x.com/example"},
                    {"type": "telegram", "url": "not-a-url"},
                ],
                "websites": [{"url": "https://example.com"}],
            }
        }
    )
    platforms = {(row["platform"], row["url"]) for row in listings}
    assert ("twitter", "https://x.com/example") in platforms
    assert ("website", "https://example.com") in platforms
    assert all(row["url"].startswith("http") for row in listings)
    assert extract_social_listings({}) == []


def test_narrative_acceleration_and_saturation_fail_closed_without_history() -> None:
    assert narrative_acceleration(0, 0) is None
    assert narrative_acceleration(4, 2) == Decimal("2.000000")
    assert narrative_saturation(2, 10) == Decimal("0.200000")
    assert narrative_saturation(1, 0) is None


def test_authenticity_does_not_treat_missing_social_as_genuine() -> None:
    missing = authenticity_verdict(
        social_count=0,
        shared_url_tokens=0,
        volume_usd=Decimal("100000"),
        holder_count=3,
        wash_flag=False,
    )
    assert missing["verdict"] == "artificial"
    assert missing["artificial_activity"] is True
    quiet = authenticity_verdict(
        social_count=0,
        shared_url_tokens=0,
        volume_usd=Decimal("1000"),
        holder_count=80,
        wash_flag=False,
    )
    assert quiet["verdict"] == "unverified"
    assert quiet["reason"] == "social_signals_unavailable"
    assert narrative_acceleration(5, 0) is None
    washed = authenticity_verdict(
        social_count=0,
        shared_url_tokens=0,
        volume_usd=Decimal("1000"),
        holder_count=80,
        wash_flag=True,
    )
    assert washed["verdict"] == "artificial"
    assert washed["artificial_activity"] is True
    coordinated = authenticity_verdict(
        social_count=1,
        shared_url_tokens=4,
        volume_usd=Decimal("1000"),
        holder_count=80,
        wash_flag=False,
    )
    assert coordinated["verdict"] == "artificial"
    assert coordinated["coordinated_promotion"] is True
    observed = authenticity_verdict(
        social_count=2,
        shared_url_tokens=1,
        volume_usd=Decimal("1000"),
        holder_count=80,
        wash_flag=False,
    )
    assert observed["verdict"] == "observed"
    assert observed["influencer_reliability"] == "unavailable"
