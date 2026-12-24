"""Provider-layer errors. Callers must not invent data when these fire."""

from __future__ import annotations


class ProviderError(Exception):
    """Base error for outbound provider calls."""

    def __init__(self, message: str, *, provider: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.provider = provider
        self.status_code = status_code


class RateLimitedError(ProviderError):
    """Provider returned HTTP 429 or an equivalent quota signal."""


class CircuitOpenError(ProviderError):
    """Circuit breaker is open; the call was not attempted."""


class ProviderUnavailableError(ProviderError):
    """Every configured endpoint failed."""


class TransientProviderError(ProviderError):
    """Retryable transport or 5xx failure."""
