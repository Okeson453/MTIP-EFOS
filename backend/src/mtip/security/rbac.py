"""Role-based access control."""

from __future__ import annotations

from enum import StrEnum


class RoleName(StrEnum):
    OWNER = "owner"
    OPERATOR = "operator"
    VIEWER = "viewer"
    AGENT = "agent"
    SIGNER = "signer"


class Permission(StrEnum):
    SYSTEM_READ = "system:read"
    AUDIT_READ = "audit:read"
    CONFIG_WRITE = "config:write"
    TRADING_READ = "trading:read"
    TRADING_EXECUTE = "trading:execute"
    RISK_OVERRIDE = "risk:override"
    SIGNING = "signing:sign"
    AGENT_INVOKE = "agent:invoke"


ROLE_PERMISSIONS: dict[RoleName, frozenset[Permission]] = {
    RoleName.OWNER: frozenset(Permission),
    RoleName.OPERATOR: frozenset(
        {
            Permission.SYSTEM_READ,
            Permission.AUDIT_READ,
            Permission.TRADING_READ,
            Permission.CONFIG_WRITE,
        }
    ),
    RoleName.VIEWER: frozenset(
        {
            Permission.SYSTEM_READ,
            Permission.AUDIT_READ,
            Permission.TRADING_READ,
        }
    ),
    RoleName.AGENT: frozenset(
        {
            Permission.SYSTEM_READ,
            Permission.TRADING_READ,
            Permission.AGENT_INVOKE,
        }
    ),
    RoleName.SIGNER: frozenset({Permission.SIGNING}),
}


def permissions_for(roles: list[str]) -> set[Permission]:
    granted: set[Permission] = set()
    for role in roles:
        try:
            granted.update(ROLE_PERMISSIONS[RoleName(role)])
        except ValueError:
            continue
    return granted


def has_permission(roles: list[str], permission: Permission) -> bool:
    return permission in permissions_for(roles)


def agent_may_sign() -> bool:
    """Agents never receive signing permission."""
    return Permission.SIGNING in ROLE_PERMISSIONS[RoleName.AGENT]
