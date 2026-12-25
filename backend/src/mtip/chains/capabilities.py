"""Explicit per-chain capability flags. Unsupported actions fail closed."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from mtip.chains.registry import supported_chain_slugs

CAPABILITY_NAMES = (
    "discovery",
    "market_data",
    "wallet_history",
    "security_screening",
    "quote",
    "simulation",
    "signing",
    "broadcast",
    "reconciliation",
)


@dataclass(frozen=True, slots=True)
class ChainCapabilities:
    discovery: bool
    market_data: bool
    wallet_history: bool
    security_screening: bool
    quote: bool
    simulation: bool
    signing: bool
    broadcast: bool
    reconciliation: bool

    def as_dict(self) -> dict[str, bool]:
        return asdict(self)

    def supports(self, name: str) -> bool:
        if name not in CAPABILITY_NAMES:
            return False
        return bool(getattr(self, name))


_SOLANA = ChainCapabilities(
    discovery=True,
    market_data=True,
    wallet_history=True,
    security_screening=True,
    quote=True,
    simulation=True,
    signing=True,
    broadcast=True,
    reconciliation=True,
)
_EVM = ChainCapabilities(
    discovery=True,
    market_data=True,
    wallet_history=False,
    security_screening=True,
    quote=True,
    simulation=True,
    signing=True,
    broadcast=True,
    reconciliation=True,
)
_REACHABILITY = ChainCapabilities(
    discovery=False,
    market_data=False,
    wallet_history=False,
    security_screening=False,
    quote=False,
    simulation=False,
    signing=False,
    broadcast=False,
    reconciliation=False,
)

_EVM_SLUGS = {
    "ethereum",
    "bnb",
    "base",
    "arbitrum",
    "polygon",
    "avalanche",
    "optimism",
}
_REACHABILITY_SLUGS = {"sui", "aptos", "ton", "tron"}


def capabilities_for(slug: str) -> ChainCapabilities:
    if slug == "solana":
        return _SOLANA
    if slug in _EVM_SLUGS:
        return _EVM
    if slug in _REACHABILITY_SLUGS:
        return _REACHABILITY
    return _REACHABILITY


def attach_capabilities(adapter: Any) -> Any:
    slug = str(getattr(adapter, "slug", "") or "")
    flags = capabilities_for(slug)
    adapter.capabilities = flags
    for name in CAPABILITY_NAMES:
        setattr(adapter, f"supports_{name}", flags.supports(name))
    return adapter


def capability_matrix() -> dict[str, dict[str, bool]]:
    return {slug: capabilities_for(slug).as_dict() for slug in supported_chain_slugs()}


def require_capability(slug: str, name: str) -> None:
    flags = capabilities_for(slug)
    if not flags.supports(name):
        raise CapabilityUnsupportedError(slug, name)


class CapabilityUnsupportedError(ValueError):
    def __init__(self, slug: str, name: str) -> None:
        self.slug = slug
        self.name = name
        super().__init__(f"{name}_unsupported_for_{slug}")
