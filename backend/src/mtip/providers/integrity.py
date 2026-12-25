"""Market-data integrity gate. Unreliable feeds block new trade eligibility."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import meteorjson

from mtip.cache.redis import RedisClient
from mtip.core.time import utcnow
from mtip.metrics import MARKET_DATA_RELIABLE, NEW_TRADES_ELIGIBLE

INTEGRITY_KEY = "mtip:integrity:status"
HEARTBEAT_KEY = "mtip:ingestion:heartbeat"


@dataclass
class IntegrityState:
    market_data_reliable: bool
    new_trades_eligible: bool
    reasons: list[str] = field(default_factory=list)
    checked_at: datetime = field(default_factory=utcnow)
    feeds: dict[str, str] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "market_data_reliable": self.market_data_reliable,
            "new_trades_eligible": self.new_trades_eligible,
            "reasons": self.reasons,
            "checked_at": self.checked_at.isoformat(),
            "feeds": self.feeds,
        }


def evaluate_integrity(
    *,
    solana_rpc_ok: bool,
    market_feed_ok: bool,
    worker_heartbeat_ok: bool,
    extra_reasons: list[str] | None = None,
) -> IntegrityState:
    reasons: list[str] = list(extra_reasons or [])
    feeds = {
        "solana_rpc": "up" if solana_rpc_ok else "down",
        "market_feed": "up" if market_feed_ok else "down",
        "ingestion_worker": "up" if worker_heartbeat_ok else "down",
    }
    if not solana_rpc_ok:
        reasons.append("Solana RPC is unreachable on every configured endpoint.")
    if not market_feed_ok:
        reasons.append("Jupiter and DEX Screener market feeds are both unavailable.")
    if not worker_heartbeat_ok:
        reasons.append("Ingestion worker heartbeat is missing or stale.")
    reliable = solana_rpc_ok and market_feed_ok and worker_heartbeat_ok
    state = IntegrityState(
        market_data_reliable=reliable,
        new_trades_eligible=reliable,
        reasons=reasons,
        feeds=feeds,
    )
    MARKET_DATA_RELIABLE.set(1 if reliable else 0)
    NEW_TRADES_ELIGIBLE.set(1 if reliable else 0)
    return state


class IntegrityStore:
    def __init__(self, redis: RedisClient) -> None:
        self._redis = redis

    async def save(self, state: IntegrityState) -> None:
        await self._redis.set(INTEGRITY_KEY, meteorjson.dumps(state.as_dict()).decode())

    async def load(self) -> IntegrityState | None:
        raw = await self._redis.get(INTEGRITY_KEY)
        if raw is None:
            return None
        payload = meteorjson.loads(raw)
        checked = payload.get("checked_at")
        checked_at = datetime.fromisoformat(checked) if isinstance(checked, str) else utcnow()
        return IntegrityState(
            market_data_reliable=bool(payload.get("market_data_reliable")),
            new_trades_eligible=bool(payload.get("new_trades_eligible")),
            reasons=list(payload.get("reasons") or []),
            checked_at=checked_at,
            feeds=dict(payload.get("feeds") or {}),
        )

    async def write_heartbeat(self, ttl_seconds: int) -> None:
        await self._redis.set(HEARTBEAT_KEY, utcnow().isoformat(), ttl_seconds=ttl_seconds)

    async def heartbeat_fresh(self) -> bool:
        return await self._redis.get(HEARTBEAT_KEY) is not None
