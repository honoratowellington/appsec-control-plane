"""Organizations, members and invitations (UX-01, IAM-02, SEC-04, SEC-06)."""

import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import Engine, Row, text

from acp import audit
from acp.config import Settings
from acp.db import bind, scoped_session
from acp.deps import OrgContext, Principal, engine_dep, principal, problem, require, settings_dep
from acp.rbac import Perm, Role
from acp.tokens import digest, new_token

router = APIRouter(prefix="/v1", tags=["organizations"])
RoleName = Literal["org_admin", "appsec", "developer", "auditor", "billing"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class OrgCreate(Strict):
    name: str = Field(min_length=1, max_length=200)
    locale: Literal["pt-BR", "en-US"] = "pt-BR"


class OrgUpdate(Strict):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    locale: Literal["pt-BR", "en-US"] | None = None
    mfa_required: bool | None = None


class SsoOut(BaseModel):
    """Company login (SAML) of the organization, configured by the operator (ADR-0023)."""

    domains: list[str]
    required: bool
    idp_mfa: bool


class OrgOut(BaseModel):
    id: uuid.UUID
    name: str
    locale: str
    mfa_required: bool
    role: RoleName | None = None
    # "consultant": reached through a time-boxed grant, not a membership (IAM-05).
    access: Literal["member", "consultant"] = "member"
    access_expires_at: datetime | None = None
    sso: SsoOut | None = None
    # Fictitious data for presentations (acp.cli demo create); the web shows a banner.
    demo: bool = False


class MeOut(BaseModel):
    id: uuid.UUID
    email: str
    email_verified: bool
    display_name: str
    mfa: bool
    organizations: list[OrgOut]
    platform_roles: list[Literal["platform_owner", "consultant"]] = []


class MemberOut(BaseModel):
    user_id: uuid.UUID
    email: str
    display_name: str
    role: RoleName
    status: Literal["active", "revoked"]
    version: int


class MemberUpdate(Strict):
    role: RoleName
    version: int = Field(ge=1)


class InviteCreate(Strict):
    email: EmailStr
    role: RoleName


class InviteOut(BaseModel):
    id: uuid.UUID
    email: str
    role: RoleName
    expires_at: datetime
    status: Literal["pending", "accepted", "revoked", "expired"]


class InviteCreated(InviteOut):
    # Shown once. Delivery by e-mail is not implemented yet; the admin shares the link.
    token: str


class InviteAccept(Strict):
    token: str = Field(min_length=20, max_length=128)


class AuditOut(BaseModel):
    id: int
    actor: str
    action: str
    target: str | None
    detail: dict[str, object]
    occurred_at: datetime


# --- session-scoped ---------------------------------------------------------------------------


@router.get("/me", response_model=MeOut)
def me(
    who: Annotated[Principal, Depends(principal)],
    settings: Annotated[Settings, Depends(settings_dep)],
    engine: Annotated[Engine, Depends(engine_dep)],
) -> MeOut:
    with scoped_session(engine, user_id=who.user_id) as s:
        u = s.execute(
            text("SELECT id, email, email_verified, display_name FROM app_user WHERE id = :u"),
            {"u": who.user_id},
        ).one()
        orgs = s.execute(
            text(
                "SELECT o.id, o.name, o.locale, o.mfa_required, o.demo, m.role FROM membership m "
                "JOIN organization o ON o.id = m.org_id "
                "WHERE m.user_id = :u AND m.status = 'active' ORDER BY o.name"
            ),
            {"u": who.user_id},
        ).all()
        platform_roles = (
            s.execute(
                text(
                    "SELECT role FROM platform_role WHERE user_id = :u AND revoked_at IS NULL "
                    "ORDER BY role"
                ),
                {"u": who.user_id},
            )
            .scalars()
            .all()
        )
        granted: Sequence[Row[Any]] = []
        if "consultant" in platform_roles:
            granted = s.execute(
                text(
                    "SELECT o.id, o.name, o.locale, o.mfa_required, g.role, g.expires_at "
                    "FROM consultant_grant g JOIN organization o ON o.id = g.org_id "
                    "WHERE g.user_id = :u AND g.revoked_at IS NULL AND g.expires_at > now() "
                    "AND NOT EXISTS (SELECT 1 FROM membership m WHERE m.org_id = g.org_id "
                    " AND m.user_id = :u AND m.status = 'active') ORDER BY o.name"
                ),
                {"u": who.user_id},
            ).all()
    return MeOut(
        id=u.id,
        email=u.email,
        email_verified=u.email_verified,
        display_name=u.display_name,
        mfa=bool(set(who.amr) & set(settings.mfa_amr_values)),
        organizations=[OrgOut(**r._mapping) for r in orgs]
        + [
            OrgOut(
                id=g.id,
                name=g.name,
                locale=g.locale,
                mfa_required=g.mfa_required,
                role=g.role,
                access="consultant",
                access_expires_at=g.expires_at,
            )
            for g in granted
        ],
        platform_roles=list(platform_roles),
    )


@router.post("/orgs", response_model=OrgOut, status_code=201)
def create_org(
    body: OrgCreate,
    who: Annotated[Principal, Depends(principal)],
    settings: Annotated[Settings, Depends(settings_dep)],
    engine: Annotated[Engine, Depends(engine_dep)],
) -> OrgOut:
    org_id = uuid.uuid4()
    with scoped_session(engine, user_id=who.user_id) as s:
        owned = s.execute(
            text("SELECT count(*) FROM membership WHERE user_id = :u AND role = 'org_admin'"),
            {"u": who.user_id},
        ).scalar_one()
        if owned >= settings.max_orgs_per_user:
            raise problem(429, "org_quota_exceeded")
        bind(s, org_id=org_id)
        s.execute(
            text(
                "INSERT INTO organization (id, name, locale, mfa_required) VALUES (:id, :n, :l, :m)"
            ),
            {"id": org_id, "n": body.name, "l": body.locale, "m": settings.default_mfa_required},
        )
        s.execute(
            text("INSERT INTO membership (org_id, user_id, role) VALUES (:o, :u, 'org_admin')"),
            {"o": org_id, "u": who.user_id},
        )
        audit.record(s, org_id, who.user_id, "org.create", str(org_id), {"name": body.name})
    return OrgOut(
        id=org_id,
        name=body.name,
        locale=body.locale,
        mfa_required=settings.default_mfa_required,
        role="org_admin",
    )


@router.post("/invitations/accept", response_model=OrgOut)
def accept_invitation(
    body: InviteAccept,
    who: Annotated[Principal, Depends(principal)],
    engine: Annotated[Engine, Depends(engine_dep)],
) -> OrgOut:
    token_hash = digest(body.token)
    with scoped_session(engine, user_id=who.user_id, invite_hash=token_hash) as s:
        inv = s.execute(
            text(
                "SELECT id, org_id, email, role FROM invitation WHERE token_hash = :h "
                "AND accepted_at IS NULL AND revoked_at IS NULL AND expires_at > now()"
            ),
            {"h": token_hash},
        ).one_or_none()
        user = s.execute(
            text("SELECT email, email_verified FROM app_user WHERE id = :u"), {"u": who.user_id}
        ).one()
        # Same answer for unknown, expired or mismatched invitations.
        if inv is None or not user.email_verified or user.email.lower() != inv.email.lower():
            raise problem(404, "invitation_not_found")
        bind(s, org_id=inv.org_id, invite_hash=None)
        s.execute(
            text(
                "INSERT INTO membership (org_id, user_id, role) VALUES (:o, :u, :r) "
                "ON CONFLICT (org_id, user_id) DO UPDATE SET role = EXCLUDED.role, "
                "status = 'active', updated_at = now(), version = membership.version + 1"
            ),
            {"o": inv.org_id, "u": who.user_id, "r": inv.role},
        )
        s.execute(
            text("UPDATE invitation SET accepted_at = now(), accepted_by = :u WHERE id = :i"),
            {"u": who.user_id, "i": inv.id},
        )
        audit.record(
            s, inv.org_id, who.user_id, "invitation.accept", str(inv.id), {"role": inv.role}
        )
        org = s.execute(
            text("SELECT id, name, locale, mfa_required, demo FROM organization WHERE id = :o"),
            {"o": inv.org_id},
        ).one()
    return OrgOut(**org._mapping, role=inv.role)


# --- organization-scoped ----------------------------------------------------------------------


@router.get("/orgs/{org_id}", response_model=OrgOut)
def get_org(ctx: Annotated[OrgContext, Depends(require(Perm.ORG_READ))]) -> OrgOut:
    org = ctx.db.execute(
        text("SELECT id, name, locale, mfa_required, demo FROM organization WHERE id = :o"),
        {"o": ctx.org_id},
    ).one()
    sso = ctx.db.execute(
        text("SELECT domains, required, idp_mfa FROM org_sso WHERE org_id = :o"),
        {"o": ctx.org_id},
    ).one_or_none()
    return OrgOut(**org._mapping, role=ctx.role.value, sso=SsoOut(**sso._mapping) if sso else None)


@router.patch("/orgs/{org_id}", response_model=OrgOut)
def update_org(
    body: OrgUpdate, ctx: Annotated[OrgContext, Depends(require(Perm.ORG_UPDATE))]
) -> OrgOut:
    changes = body.model_dump(exclude_none=True)
    if changes:
        sets = ", ".join(f"{k} = :{k}" for k in changes)  # keys come from the schema, not input
        ctx.db.execute(
            text(f"UPDATE organization SET {sets} WHERE id = :o"),
            {**changes, "o": ctx.org_id},
        )
        audit.record(ctx.db, ctx.org_id, ctx.user_id, "org.update", str(ctx.org_id), changes)
    return get_org(ctx)


@router.get("/orgs/{org_id}/members", response_model=list[MemberOut])
def list_members(
    ctx: Annotated[OrgContext, Depends(require(Perm.MEMBER_READ))],
    include_revoked: bool = False,
) -> list[MemberOut]:
    rows = ctx.db.execute(
        text(
            "SELECT m.user_id, u.email, u.display_name, m.role, m.status, m.version "
            "FROM membership m JOIN app_user u ON u.id = m.user_id WHERE m.org_id = :o "
            "AND (:all OR m.status = 'active') ORDER BY u.email"
        ),
        {"o": ctx.org_id, "all": include_revoked},
    ).all()
    return [MemberOut(**r._mapping) for r in rows]


def _active_admins(ctx: OrgContext) -> int:
    n: int = ctx.db.execute(
        text(
            "SELECT count(*) FROM membership WHERE org_id = :o AND role = 'org_admin' "
            "AND status = 'active'"
        ),
        {"o": ctx.org_id},
    ).scalar_one()
    return n


def _member(ctx: OrgContext, user_id: uuid.UUID):  # type: ignore[no-untyped-def]
    row = ctx.db.execute(
        text(
            "SELECT role, status, version FROM membership WHERE org_id = :o AND user_id = :u "
            "FOR UPDATE"
        ),
        {"o": ctx.org_id, "u": user_id},
    ).one_or_none()
    if row is None or row.status != "active":
        raise problem(404, "not_found")
    return row


@router.patch("/orgs/{org_id}/members/{user_id}", response_model=MemberOut)
def update_member(
    user_id: uuid.UUID,
    body: MemberUpdate,
    ctx: Annotated[OrgContext, Depends(require(Perm.MEMBER_MANAGE))],
) -> MemberOut:
    current = _member(ctx, user_id)
    if current.version != body.version:
        raise problem(409, "version_conflict")
    if (
        current.role == Role.ORG_ADMIN
        and body.role != Role.ORG_ADMIN.value
        and _active_admins(ctx) <= 1
    ):
        raise problem(409, "last_admin")
    ctx.db.execute(
        text(
            "UPDATE membership SET role = :r, updated_at = now(), version = version + 1 "
            "WHERE org_id = :o AND user_id = :u"
        ),
        {"r": body.role, "o": ctx.org_id, "u": user_id},
    )
    audit.record(
        ctx.db,
        ctx.org_id,
        ctx.user_id,
        "member.role_change",
        str(user_id),
        {"from": current.role, "to": body.role},
    )
    return next(m for m in list_members(ctx, include_revoked=False) if m.user_id == user_id)


@router.delete("/orgs/{org_id}/members/{user_id}", status_code=204)
def remove_member(
    user_id: uuid.UUID, ctx: Annotated[OrgContext, Depends(require(Perm.MEMBER_MANAGE))]
) -> Response:
    current = _member(ctx, user_id)
    if current.role == Role.ORG_ADMIN and _active_admins(ctx) <= 1:
        raise problem(409, "last_admin")
    ctx.db.execute(
        text(
            "UPDATE membership SET status = 'revoked', updated_at = now(), version = version + 1 "
            "WHERE org_id = :o AND user_id = :u"
        ),
        {"o": ctx.org_id, "u": user_id},
    )
    audit.record(
        ctx.db, ctx.org_id, ctx.user_id, "member.revoke", str(user_id), {"role": current.role}
    )
    return Response(status_code=204)


InviteStatus = Literal["pending", "accepted", "revoked", "expired"]


def _invite_status(
    accepted: object, revoked: object, expires: datetime, now: datetime
) -> InviteStatus:
    if accepted:
        return "accepted"
    if revoked:
        return "revoked"
    return "expired" if expires <= now else "pending"


@router.get("/orgs/{org_id}/invitations", response_model=list[InviteOut])
def list_invitations(
    ctx: Annotated[OrgContext, Depends(require(Perm.MEMBER_INVITE))],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[InviteOut]:
    rows = ctx.db.execute(
        text(
            "SELECT id, email, role, expires_at, accepted_at, revoked_at, now() AS now "
            "FROM invitation WHERE org_id = :o ORDER BY created_at DESC LIMIT :l"
        ),
        {"o": ctx.org_id, "l": limit},
    ).all()
    return [
        InviteOut(
            id=r.id,
            email=r.email,
            role=r.role,
            expires_at=r.expires_at,
            status=_invite_status(r.accepted_at, r.revoked_at, r.expires_at, r.now),
        )
        for r in rows
    ]


@router.post("/orgs/{org_id}/invitations", response_model=InviteCreated, status_code=201)
def create_invitation(
    body: InviteCreate,
    ctx: Annotated[OrgContext, Depends(require(Perm.MEMBER_INVITE))],
    settings: Annotated[Settings, Depends(settings_dep)],
) -> InviteCreated:
    pending = ctx.db.execute(
        text(
            "SELECT count(*) FROM invitation WHERE org_id = :o AND accepted_at IS NULL "
            "AND revoked_at IS NULL AND expires_at > now()"
        ),
        {"o": ctx.org_id},
    ).scalar_one()
    if pending >= settings.max_pending_invitations_per_org:
        raise problem(429, "invitation_quota_exceeded")
    raw, token_hash = new_token()
    row = ctx.db.execute(
        text(
            "INSERT INTO invitation (org_id, email, role, token_hash, invited_by, expires_at) "
            "VALUES (:o, :e, :r, :h, :by, now() + make_interval(days => :d)) "
            "RETURNING id, expires_at"
        ),
        {
            "o": ctx.org_id,
            "e": str(body.email).lower(),
            "r": body.role,
            "h": token_hash,
            "by": ctx.user_id,
            "d": settings.invitation_ttl_days,
        },
    ).one()
    audit.record(
        ctx.db,
        ctx.org_id,
        ctx.user_id,
        "invitation.create",
        str(row.id),
        {"email": str(body.email).lower(), "role": body.role},
    )
    return InviteCreated(
        id=row.id,
        email=str(body.email).lower(),
        role=body.role,
        expires_at=row.expires_at,
        status="pending",
        token=raw,
    )


@router.delete("/orgs/{org_id}/invitations/{invitation_id}", status_code=204)
def revoke_invitation(
    invitation_id: uuid.UUID, ctx: Annotated[OrgContext, Depends(require(Perm.MEMBER_INVITE))]
) -> Response:
    done = ctx.db.execute(
        text(
            "UPDATE invitation SET revoked_at = now() WHERE id = :i AND org_id = :o "
            "AND accepted_at IS NULL AND revoked_at IS NULL RETURNING id"
        ),
        {"i": invitation_id, "o": ctx.org_id},
    ).scalar_one_or_none()
    if done is None:
        raise problem(404, "not_found")
    audit.record(ctx.db, ctx.org_id, ctx.user_id, "invitation.revoke", str(invitation_id))
    return Response(status_code=204)


@router.get("/orgs/{org_id}/audit", response_model=list[AuditOut])
def list_audit(
    ctx: Annotated[OrgContext, Depends(require(Perm.AUDIT_READ))],
    before: Annotated[int | None, Query(ge=1)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    action: Annotated[str | None, Query(max_length=64, pattern=r"^[a-z_]+(\.[a-z_]+)?$")] = None,
) -> list[AuditOut]:
    """`action` filters by an exact action ("system.create") or its family ("system")."""
    rows = ctx.db.execute(
        text(
            "SELECT id, actor, action, target, detail, occurred_at FROM audit_event "
            "WHERE org_id = :o AND (CAST(:b AS bigint) IS NULL OR id < :b) "
            "AND (CAST(:a AS text) IS NULL OR action = :a OR split_part(action, '.', 1) = :a) "
            "ORDER BY id DESC LIMIT :l"
        ),
        {"o": ctx.org_id, "b": before, "l": limit, "a": action},
    ).all()
    return [AuditOut(**r._mapping) for r in rows]
