"""Extract attributable social listings. Engagement is never inferred from a URL."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

ALLOWED_PLATFORMS = frozenset({"twitter", "x", "telegram", "discord", "website", "tiktok"})


def extract_social_listings(pair_row: dict[str, Any]) -> list[dict[str, str]]:
    """Return DexScreener-attributed social or website links when the pair payload has them."""
    info = pair_row.get("info")
    if not isinstance(info, dict):
        return []
    listings: list[dict[str, str]] = []
    socials = info.get("socials")
    if isinstance(socials, list):
        for item in socials:
            if not isinstance(item, dict):
                continue
            platform = str(item.get("type") or item.get("platform") or "").strip().lower()
            url = str(item.get("url") or "").strip()
            if platform == "x":
                platform = "twitter"
            if platform in ALLOWED_PLATFORMS and _usable_url(url):
                listings.append({"platform": platform, "url": url[:512]})
    websites = info.get("websites")
    if isinstance(websites, list):
        for item in websites:
            url = ""
            if isinstance(item, dict):
                url = str(item.get("url") or "").strip()
            elif isinstance(item, str):
                url = item.strip()
            if _usable_url(url):
                listings.append({"platform": "website", "url": url[:512]})
    unique: dict[tuple[str, str], dict[str, str]] = {}
    for row in listings:
        unique[(row["platform"], row["url"])] = row
    return list(unique.values())


def _usable_url(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)
