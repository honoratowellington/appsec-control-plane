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


ROLE_PERMISSIONS: dict[Role, frozenset[Perm]] = {
    Role.ORG_ADMIN: frozenset(
        {
            Perm.ORG_READ,
            Perm.ORG_UPDATE,
            Perm.MEMBER_READ,
            Perm.MEMBER_INVITE,
            Perm.MEMBER_MANAGE,
            Perm.AUDIT_READ,
            Perm.BILLING_READ,
        }
    ),
    Role.APPSEC: frozenset({Perm.ORG_READ, Perm.MEMBER_READ, Perm.AUDIT_READ}),
    Role.DEVELOPER: frozenset({Perm.ORG_READ}),
    Role.AUDITOR: frozenset({Perm.ORG_READ, Perm.MEMBER_READ, Perm.AUDIT_READ}),
    Role.BILLING: frozenset({Perm.ORG_READ, Perm.BILLING_READ}),
}


def allowed(role: Role, perm: Perm) -> bool:
    return perm in ROLE_PERMISSIONS[role]
