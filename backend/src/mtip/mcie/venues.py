"""Modular launchpad and DEX venue registry for MCIE discovery."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

LaunchpadHook = Callable[[dict[str, Any]], dict[str, Any] | None]
VenueHook = Callable[[dict[str, Any]], dict[str, Any] | None]

LAUNCHPADS: dict[str, LaunchpadHook] = {}
DEX_VENUES: dict[str, VenueHook] = {}

DEFAULT_LAUNCHPADS = ("pump.fun", "bonk.fun")
DEFAULT_DEX_VENUES = ("raydium", "meteora", "orca", "jupiter")


def register_launchpad(name: str, hook: LaunchpadHook) -> None:
    LAUNCHPADS[name] = hook


def register_dex_venue(name: str, hook: VenueHook) -> None:
    DEX_VENUES[name] = hook


def known_launchpads() -> tuple[str, ...]:
    return tuple(dict.fromkeys([*DEFAULT_LAUNCHPADS, *LAUNCHPADS]))


def known_dex_venues() -> tuple[str, ...]:
    return tuple(dict.fromkeys([*DEFAULT_DEX_VENUES, *DEX_VENUES]))


def _identity(payload: dict[str, Any]) -> dict[str, Any]:
    return payload


for _name in DEFAULT_LAUNCHPADS:
    register_launchpad(_name, _identity)
for _name in DEFAULT_DEX_VENUES:
    register_dex_venue(_name, _identity)
