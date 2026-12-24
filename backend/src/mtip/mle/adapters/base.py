"""Execution adapter protocol. Each chain keeps its own mechanics."""

from __future__ import annotations

from typing import Any, Protocol


class ExecutionAdapter(Protocol):
    slug: str
    family: str
    execution_supported: bool

    async def readiness(self) -> dict[str, Any]:
        """Return chain capability without fabricating a route or fill."""

    async def quote(self, request: dict[str, Any]) -> dict[str, Any]:
        """Return a live route quote or an explicit unavailable reason."""

    async def simulate(self, unsigned_payload: str) -> dict[str, Any]:
        """Simulate an unsigned transaction. Fail closed when simulation cannot run."""
