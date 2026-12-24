"""Independent Solana venue probes. A failed probe stays unavailable."""

from __future__ import annotations

from typing import Any

from mtip.config import Settings
from mtip.providers.errors import ProviderError
from mtip.providers.http import HttpProvider
from mtip.providers.market import (
    JupiterClient,
    MeteoraClient,
    OrcaClient,
    PumpFunClient,
    RaydiumClient,
)


async def probe_solana_venues(settings: Settings, http: HttpProvider) -> list[dict[str, Any]]:
    jupiter = JupiterClient(settings, http)
    raydium = RaydiumClient(settings, http)
    meteora = MeteoraClient(settings, http)
    orca = OrcaClient(settings, http)
    pumpfun = PumpFunClient(settings, http)
    probes = [
        ("jupiter", _jupiter_probe(jupiter)),
        ("raydium", _count_probe(raydium.pools(page_size=3))),
        ("meteora", _count_probe(meteora.pools(page_size=3))),
        ("orca", _count_probe(orca.pools(limit=3))),
        ("pumpfun", _count_probe(pumpfun.currently_live(limit=3))),
        ("bonkfun", _count_probe(raydium.bonk_launches(size=3))),
    ]
    results: list[dict[str, Any]] = []
    for name, probe in probes:
        try:
            count = await probe
            results.append(
                {
                    "venue": name,
                    "status": "up" if count > 0 else "empty",
                    "observed": count,
                    "reason": None if count > 0 else "venue returned no observed markets",
                }
            )
        except ProviderError as exc:
            results.append(
                {
                    "venue": name,
                    "status": "unavailable",
                    "observed": None,
                    "reason": str(exc),
                }
            )
        except Exception as exc:  # noqa: BLE001
            results.append(
                {
                    "venue": name,
                    "status": "unavailable",
                    "observed": None,
                    "reason": str(exc),
                }
            )
    return results


async def _jupiter_probe(client: JupiterClient) -> int:
    rows = await client.recent_tokens()
    return len(rows)


async def _count_probe(awaitable: Any) -> int:
    rows = await awaitable
    return len(rows) if isinstance(rows, list) else 0
