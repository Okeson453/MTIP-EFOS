"""Circuit breaker for provider endpoints."""

from __future__ import annotations

import time
from enum import StrEnum

from mtip.metrics import PROVIDER_CIRCUIT


class CircuitState(StrEnum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreaker:
    def __init__(
        self,
        name: str,
        *,
        failure_threshold: int,
        reset_seconds: float,
    ) -> None:
        self.name = name
        self.failure_threshold = failure_threshold
        self.reset_seconds = reset_seconds
        self.state = CircuitState.CLOSED
        self.failures = 0
        self.opened_at = 0.0
        PROVIDER_CIRCUIT.labels(provider=name).set(0)

    def allow(self) -> bool:
        if self.state is CircuitState.OPEN:
            if time.monotonic() - self.opened_at >= self.reset_seconds:
                self.state = CircuitState.HALF_OPEN
                return True
            return False
        return True

    def record_success(self) -> None:
        self.failures = 0
        self.state = CircuitState.CLOSED
        PROVIDER_CIRCUIT.labels(provider=self.name).set(0)

    def record_failure(self) -> None:
        self.failures += 1
        if self.state is CircuitState.HALF_OPEN or self.failures >= self.failure_threshold:
            self.state = CircuitState.OPEN
            self.opened_at = time.monotonic()
            PROVIDER_CIRCUIT.labels(provider=self.name).set(1)

    def snapshot(self) -> dict[str, str | int]:
        return {
            "name": self.name,
            "state": self.state.value,
            "failures": self.failures,
        }
