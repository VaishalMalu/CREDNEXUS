"""Role-Based Access Control (RBAC) and Agent Permission Boundaries."""

from __future__ import annotations

from enum import StrEnum

from crednexus.shared.exceptions import AuthorizationError
from crednexus.shared.security.jwt_auth import AuthenticatedUser


class UserRole(StrEnum):
    BORROWER = "borrower"
    CREDIT_OFFICER = "credit_officer"
    ADMIN = "admin"
    AGENT_SYSTEM = "agent_system"


# Narrowly scoped permissions enforced at API and agent boundaries.
ROLE_PERMISSIONS: dict[str, set[str]] = {
    UserRole.BORROWER: {
        "application:create",
        "application:read_own",
        "document:upload",
        "evidence:respond",
        "verification:participate",
    },
    UserRole.CREDIT_OFFICER: {
        "application:read_all",
        "document:review",
        "underwriting:run_agents",
        "evidence:request",
        "cam:generate",
        "approval:decide",
        "ledger:post",
        "verification:review",
    },
    UserRole.ADMIN: {
        "application:read_all",
        "document:review",
        "admin:policy",
        "admin:users",
        "admin:audit",
        "admin:models",
        "admin:datasets",
    },
    # Agents can NEVER approve loans, change roles, alter audit logs, or override policy limits.
    UserRole.AGENT_SYSTEM: {
        "document:review",
        "cam:generate",
        "underwriting:investigate",
    },
}


def require_roles(user: AuthenticatedUser, *allowed_roles: UserRole) -> None:
    allowed = {r.value for r in allowed_roles}
    if user.role_name not in allowed:
        raise AuthorizationError(
            f"Role '{user.role_name}' is not authorized for this operation.",
            details={"required_roles": sorted(allowed)},
        )


def require_permission(user: AuthenticatedUser, permission: str) -> None:
    perms = ROLE_PERMISSIONS.get(user.role_name, set())
    if permission not in perms:
        raise AuthorizationError(
            f"Missing required permission '{permission}' for role '{user.role_name}'.",
        )
