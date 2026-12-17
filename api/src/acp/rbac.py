"""Role-based authorization for organization members (IAM-02).

Checked server-side on every route. Hiding a button is never the control.
"""

from enum import StrEnum


class Role(StrEnum):
    ORG_ADMIN = "org_admin"
    APPSEC = "appsec"
    DEVELOPER = "developer"
    AUDITOR = "auditor"
    BILLING = "billing"


class Perm(StrEnum):
    ORG_READ = "org.read"
    ORG_UPDATE = "org.update"
    MEMBER_READ = "member.read"
    MEMBER_INVITE = "member.invite"
    MEMBER_MANAGE = "member.manage"
    AUDIT_READ = "audit.read"
    BILLING_READ = "billing.read"
    SYSTEM_READ = "system.read"
    SYSTEM_MANAGE = "system.manage"
    ASSET_READ = "asset.read"
    ASSET_MANAGE = "asset.manage"
    POLICY_READ = "policy.read"
    POLICY_MANAGE = "policy.manage"
    FINDING_READ = "finding.read"
    FINDING_TRIAGE = "finding.triage"
    CODE_MANAGE = "code.manage"
    ORG_EXPORT = "org.export"


_READ_INVENTORY = {Perm.SYSTEM_READ, Perm.ASSET_READ, Perm.POLICY_READ, Perm.FINDING_READ}
_MANAGE_INVENTORY = {
    Perm.SYSTEM_MANAGE,
    Perm.ASSET_MANAGE,
    Perm.POLICY_MANAGE,
    Perm.FINDING_TRIAGE,
    Perm.CODE_MANAGE,
}

ROLE_PERMISSIONS: dict[Role, frozenset[Perm]] = {
    Role.ORG_ADMIN: frozenset(
        {
            *_READ_INVENTORY,
            *_MANAGE_INVENTORY,
            Perm.ORG_READ,
            Perm.ORG_UPDATE,
            Perm.MEMBER_READ,
            Perm.MEMBER_INVITE,
            Perm.MEMBER_MANAGE,
            Perm.AUDIT_READ,
            Perm.BILLING_READ,
            # Everything the organization holds, in one file: Administrator only.
            Perm.ORG_EXPORT,
        }
    ),
    Role.APPSEC: frozenset(
        {*_READ_INVENTORY, *_MANAGE_INVENTORY, Perm.ORG_READ, Perm.MEMBER_READ, Perm.AUDIT_READ}
    ),
    # Developers read only systems assigned to them (scope_limited) and what links to them.
    Role.DEVELOPER: frozenset({*_READ_INVENTORY, Perm.ORG_READ}),
    Role.AUDITOR: frozenset({*_READ_INVENTORY, Perm.ORG_READ, Perm.MEMBER_READ, Perm.AUDIT_READ}),
    Role.BILLING: frozenset({Perm.ORG_READ, Perm.BILLING_READ}),
}


def allowed(role: Role, perm: Perm) -> bool:
    return perm in ROLE_PERMISSIONS[role]


def scope_limited(role: Role) -> bool:
    """Roles that see inventory only through explicit system assignments (IAM-03)."""
    return role == Role.DEVELOPER
