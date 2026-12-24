"""Domain and API errors."""

from __future__ import annotations


class MTIPError(Exception):
    """Base error for MTIP domain failures."""

    def __init__(self, message: str, *, code: str = "mtip_error") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


class ConfigurationError(MTIPError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code="configuration_error")


class AuthorizationError(MTIPError):
    def __init__(self, message: str = "not authorized") -> None:
        super().__init__(message, code="authorization_error")


class AuthenticationError(MTIPError):
    def __init__(self, message: str = "authentication required") -> None:
        super().__init__(message, code="authentication_error")


class DependencyUnavailableError(MTIPError):
    def __init__(self, dependency: str, detail: str) -> None:
        super().__init__(f"{dependency} unavailable: {detail}", code="dependency_unavailable")
        self.dependency = dependency


class SigningIsolationError(MTIPError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code="signing_isolation_error")


class EventContractError(MTIPError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code="event_contract_error")
