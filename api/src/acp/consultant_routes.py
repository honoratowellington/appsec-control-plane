"""Consultant access (IAM-05): granted by the customer, for a role and at most 90 days."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import Engine, text

from acp import audit
from acp.db import scoped_session
from acp.deps import OrgContext, Principal, engine_dep, principal, problem, require
from acp.rbac import Perm

router = APIRouter(prefix="/v1", tags=["consultants"])
MAX_DAYS = 90


class GrantCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    role: Literal["appsec", "auditor"]
    days: int = Field(ge=1, le=MAX_DAYS)
    reason: str = Field(min_length=10, max_length=1000)


class GrantOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    email: str
    role: Literal["appsec", "auditor"]
    reason: str
    granted_by_email: str | None
    created_at: datetime
    expires_at: datetime
    revoked_at: datetime | None
    status: Literal["active", "expired", "revoked"]


class CustomerOut(BaseModel):
    org_id: uuid.UUID
    name: str
    role: Literal["appsec", "auditor"]
    expires_at: datetime
    granted_at: datetime


GRANT_SELECT = (
    "SELECT g.id, g.user_id, u.email, g.role, g.reason, gb.email AS granted_by_email, "
    "g.created_at, g.expires_at, g.revoked_at, CASE WHEN g.revoked_at IS NOT NULL THEN 'revoked' "
    "WHEN g.expires_at <= now() THEN 'expired' ELSE 'active' END AS status "
    "FROM consultant_grant g JOIN app_user u ON u.id = g.user_id "
    "LEFT JOIN app_user gb ON gb.id = g.granted_by "
)


@router.get("/orgs/{org_id}/consultant-grants", response_model=list[GrantOut])
def list_grants(
    ctx: Annotated[OrgContext, Depends(require(Perm.MEMBER_READ))],
) -> list[GrantOut]:
    rows = ctx.db.execute(
        text(GRANT_SELECT + "WHERE g.org_id = :o ORDER BY g.created_at DESC LIMIT 200"),
        {"o": ctx.org_id},
    ).all()
    return [GrantOut(**r._mapping) for r in rows]


@router.post("/orgs/{org_id}/consultant-grants", response_model=GrantOut, status_code=201)
def create_grant(
    body: GrantCreate,
    ctx: Annotated[OrgContext, Depends(require(Perm.MEMBER_MANAGE))],
) -> GrantOut:
    if ctx.grant_id is not None:  # a consultant can never extend consultant access
        raise problem(403, "forbidden")
    uid = ctx.db.execute(
        text("SELECT acp_find_consultant(:e)"), {"e": str(body.email)}
    ).scalar_one()
    if uid is None:
        raise problem(422, "consultant_not_found")
    is_member = ctx.db.execute(
        text("SELECT 1 FROM membership WHERE org_id = :o AND user_id = :u AND status = 'active'"),
        {"o": ctx.org_id, "u": uid},
    ).first()
    if is_member:
        raise problem(409, "already_member")
    active = ctx.db.execute(
        text(
            "SELECT 1 FROM consultant_grant WHERE org_id = :o AND user_id = :u "
            "AND revoked_at IS NULL AND expires_at > now()"
        ),
        {"o": ctx.org_id, "u": uid},
    ).first()
    if active:
        raise problem(409, "grant_exists")
    # An expired, never-revoked grant still holds the unique slot: close it first.
    ctx.db.execute(
        text(
            "UPDATE consultant_grant SET revoked_at = expires_at "
            "WHERE org_id = :o AND user_id = :u AND revoked_at IS NULL AND expires_at <= now()"
        ),
        {"o": ctx.org_id, "u": uid},
    )
    gid = ctx.db.execute(
        text(
            "INSERT INTO consultant_grant (org_id, user_id, role, reason, granted_by, expires_at) "
            "VALUES (:o, :u, :r, :why, :by, now() + make_interval(days => :d)) RETURNING id"
        ),
        {
            "o": ctx.org_id,
            "u": uid,
            "r": body.role,
            "why": body.reason,
            "by": ctx.user_id,
            "d": body.days,
        },
    ).scalar_one()
    audit.record(
        ctx.db,
        ctx.org_id,
        ctx.user_id,
        "consultant.grant",
        f"grant:{gid}",
        {"consultant": str(body.email), "role": body.role, "days": body.days},
    )
    row = ctx.db.execute(text(GRANT_SELECT + "WHERE g.id = :g"), {"g": gid}).one()
    return GrantOut(**row._mapping)


@router.delete("/orgs/{org_id}/consultant-grants/{grant_id}", status_code=204)
def revoke_grant(
    grant_id: uuid.UUID,
    ctx: Annotated[OrgContext, Depends(require(Perm.MEMBER_MANAGE))],
) -> None:
    if ctx.grant_id is not None:
        raise problem(403, "forbidden")
    done = ctx.db.execute(
        text(
            "UPDATE consultant_grant SET revoked_at = now(), revoked_by = :by "
            "WHERE id = :g AND org_id = :o AND revoked_at IS NULL RETURNING id"
        ),
        {"g": grant_id, "o": ctx.org_id, "by": ctx.user_id},
    ).scalar_one_or_none()
    if done is None:
        raise problem(404, "not_found")
    audit.record(ctx.db, ctx.org_id, ctx.user_id, "consultant.revoke", f"grant:{grant_id}", {})


@router.get("/consultant/customers", response_model=list[CustomerOut])
def my_customers(
    who: Annotated[Principal, Depends(principal)],
    engine: Annotated[Engine, Depends(engine_dep)],
) -> list[CustomerOut]:
    """The consultant's workspace: customers that currently grant access, and until when."""
    with scoped_session(engine, user_id=who.user_id) as s:
        is_consultant = s.execute(
            text(
                "SELECT 1 FROM platform_role WHERE user_id = :u AND role = 'consultant' "
                "AND revoked_at IS NULL"
            ),
            {"u": who.user_id},
        ).first()
        if is_consultant is None:
            raise problem(404, "not_found")
        rows = s.execute(
            text(
                "SELECT g.org_id, o.name, g.role, g.expires_at, g.created_at AS granted_at "
                "FROM consultant_grant g JOIN organization o ON o.id = g.org_id "
                "WHERE g.user_id = :u AND g.revoked_at IS NULL AND g.expires_at > now() "
                "ORDER BY g.expires_at"
            ),
            {"u": who.user_id},
        ).all()
    return [CustomerOut(**r._mapping) for r in rows]
