"""Default-deny authentication policy for HTTP and WebSocket routes."""

from __future__ import annotations

PUBLIC_HTTP_PATHS = frozenset(
    {
        "/health",
        "/ready",
        "/api/v1/auth/login",
        "/api/v1/auth/refresh",
        "/api/v1/auth/mfa/verify",
        "/metrics",
    }
)

PUBLIC_HTTP_PREFIXES_DEV = (
    "/docs",
    "/redoc",
    "/openapi.json",
)

AUTH_POLICY_ATTR = "mtip_auth_policy"


def is_public_http_path(path: str, *, environment: str) -> bool:
    if path in PUBLIC_HTTP_PATHS:
        return True
    if environment != "production" and (
        path in PUBLIC_HTTP_PREFIXES_DEV or path.startswith("/docs") or path.startswith("/redoc")
    ):
        return True
    return False


def mark_auth_policy(endpoint: object, policy: str) -> object:
    setattr(endpoint, AUTH_POLICY_ATTR, policy)
    return endpoint


def required_scope_for(path: str, method: str) -> str | None:
    verb = method.upper()
    if path.startswith("/api/v1/rme/emergency") or path.startswith("/api/v1/rme/mode"):
        return "risk:override"
    if path.startswith("/api/v1/rme/sign") or path.startswith("/api/v1/mle/execute"):
        return "trading:execute" if verb != "GET" else "trading:read"
    if path.startswith("/api/v1/capital") and verb in {"POST", "PUT", "PATCH", "DELETE"}:
        return "risk:override"
    if path.startswith("/api/v1/mse/strategies/") and path.endswith("/promote-live"):
        return "risk:override"
    if path.startswith("/api/v1/auth/api-keys") or path.startswith("/api/v1/security"):
        return "config:write" if verb != "GET" else "system:read"
    if verb in {"POST", "PUT", "PATCH", "DELETE"}:
        return "config:write"
    if path.startswith("/api/v1/audit") or path.startswith("/api/v1/aal/audit"):
        return "audit:read"
    trading_prefixes = (
        "/api/v1/mle",
        "/api/v1/rme",
        "/api/v1/ledger",
        "/api/v1/tae",
        "/api/v1/portfolio",
        "/api/v1/orders",
        "/api/v1/positions",
    )
    if any(path.startswith(prefix) for prefix in trading_prefixes):
        return "trading:read"
    if path.startswith("/api/v1/"):
        return "system:read"
    return None
