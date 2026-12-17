"""Owner console (OWN-01/02/05, IAM-04): business view of customers, never their technical data.

The Owner context reads organizations, contracts, consultant grants, staff and per-org usage
counters. The database has no Owner policy on systems, assets, policies, members or tenant
audit events, so those stay unreadable here by construction.
"""

import json
import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator
from sqlalchemy import text
from sqlalchemy.orm import Session

from acp import __version__
from acp.deps import PlatformContext, platform_owner, problem

router = APIRouter(prefix="/v1/platform", tags=["platform"])

ContractStatus = Literal["trial", "active", "suspended", "ended"]
PlatformRole = Literal["platform_owner", "consultant"]


class Contract(BaseModel):
    status: ContractStatus
    plan: str
    starts_on: date | None
    ends_on: date | None
    notes: str
    version: int
    updated_at: datetime | None


class ContractPut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base_version: int = Field(ge=0)
    status: ContractStatus
    plan: str = Field(default="", max_length=100)
    starts_on: date | None = None
    ends_on: date | None = None
    notes: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def dates(self) -> "ContractPut":
        if self.starts_on and self.ends_on and self.ends_on < self.starts_on:
            raise ValueError("ends_on before starts_on")
        return self


class Customer(BaseModel):
    org_id: uuid.UUID
    name: str
    created_at: datetime
    mfa_required: bool
    members_active: int
    systems_active: int
    assets_active: int
    last_activity_at: datetime | None
    active_consultant_grants: int
    contract: Contract | None
    code_repositories_active: int
    findings_open: int
    max_code_repositories: int
    entitlement_version: int


class EntitlementPut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base_version: int = Field(ge=0)
    max_code_repositories: int = Field(ge=0, le=1000)


class Overview(BaseModel):
    api_version: str
    schema_version: str
    database: Literal["ok"]
    customers: int
    customers_by_contract: dict[str, int]
    members_active: int
    systems_active: int
    assets_active: int
    active_consultant_grants: int
    active_customers_7d: int
    revenue: Literal["not_available"] = "not_available"
    costs: Literal["not_available"] = "not_available"


class StaffOut(BaseModel):
    user_id: uuid.UUID
    email: str
    role: PlatformRole
    granted_by: str
    granted_at: datetime


class StaffCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    role: Literal["consultant"]  # Owners are granted only through the CLI (break-glass path)


class PortfolioOut(BaseModel):
    grant_id: uuid.UUID
    org_id: uuid.UUID
    customer: str
    consultant_email: str
    role: Literal["appsec", "auditor"]
    created_at: datetime
    expires_at: datetime


class PlatformAudit(BaseModel):
    id: int
    actor: str
    action: str
    target: str | None
    detail: dict[str, object]
    occurred_at: datetime


def record(
    db: Session, actor: uuid.UUID | str, action: str, target: str, detail: dict[str, object]
) -> None:
    db.execute(
        text(
            "INSERT INTO platform_audit_event (actor, action, target, detail) "
            "VALUES (:a, :act, :t, CAST(:d AS jsonb))"
        ),
        {"a": str(actor), "act": action, "t": target, "d": json.dumps(detail)},
    )


# scope="function": commit before the response is sent (same reason as deps.require).
Ctx = Annotated[PlatformContext, Depends(platform_owner, scope="function")]

CUSTOMERS = (
    "SELECT o.id AS org_id, o.name, o.created_at, o.mfa_required, "
    "COALESCE(u.members_active, 0) AS members_active, COALESCE(u.systems_active, 0) AS "
    "systems_active, COALESCE(u.assets_active, 0) AS assets_active, u.last_activity_at, "
    "(SELECT count(*) FROM consultant_grant g WHERE g.org_id = o.id AND g.revoked_at IS NULL "
    " AND g.expires_at > now()) AS active_consultant_grants, "
    "c.status, c.plan, c.starts_on, c.ends_on, c.notes, c.version, c.updated_at, "
    "COALESCE(u.code_repositories_active, 0) AS code_repositories_active, "
    "COALESCE(u.findings_open, 0) AS findings_open, "
    "COALESCE(e.max_code_repositories, 1) AS max_code_repositories, "
    "COALESCE(e.version, 0) AS entitlement_version "
    "FROM organization o LEFT JOIN org_usage u ON u.org_id = o.id "
    "LEFT JOIN customer_contract c ON c.org_id = o.id "
    "LEFT JOIN org_entitlement e ON e.org_id = o.id "
)


def _customer(r: object) -> Customer:
    m = r._mapping  # type: ignore[attr-defined]
    contract = (
        Contract(
            status=m["status"],
            plan=m["plan"],
            starts_on=m["starts_on"],
            ends_on=m["ends_on"],
            notes=m["notes"],
            version=m["version"],
            updated_at=m["updated_at"],
        )
        if m["status"] is not None
        else None
    )
    return Customer(
        org_id=m["org_id"],
        name=m["name"],
        created_at=m["created_at"],
        mfa_required=m["mfa_required"],
        members_active=m["members_active"],
        systems_active=m["systems_active"],
        assets_active=m["assets_active"],
        last_activity_at=m["last_activity_at"],
        active_consultant_grants=m["active_consultant_grants"],
        contract=contract,
        code_repositories_active=m["code_repositories_active"],
        findings_open=m["findings_open"],
        max_code_repositories=m["max_code_repositories"],
        entitlement_version=m["entitlement_version"],
    )


@router.get("/overview", response_model=Overview)
def overview(ctx: Ctx) -> Overview:
    db = ctx.db
    t = db.execute(
        text(
            "SELECT count(*) AS customers, "
            "COALESCE(sum(u.members_active), 0) AS members, "
            "COALESCE(sum(u.systems_active), 0) AS systems, "
            "COALESCE(sum(u.assets_active), 0) AS assets, "
            "count(*) FILTER (WHERE u.last_activity_at > now() - interval '7 days') AS active7 "
            "FROM organization o LEFT JOIN org_usage u ON u.org_id = o.id"
        )
    ).one()
    by_contract = {
        r.status: r.n
        for r in db.execute(
            text(
                "SELECT COALESCE(c.status, 'none') AS status, count(*) AS n FROM organization o "
                "LEFT JOIN customer_contract c ON c.org_id = o.id GROUP BY 1"
            )
        ).all()
    }
    grants = db.execute(
        text(
            "SELECT count(*) FROM consultant_grant WHERE revoked_at IS NULL AND expires_at > now()"
        )
    ).scalar_one()
    schema = db.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    return Overview(
        api_version=__version__,
        schema_version=schema,
        database="ok",
        customers=t.customers,
        customers_by_contract=by_contract,
        members_active=t.members,
        systems_active=t.systems,
        assets_active=t.assets,
        active_consultant_grants=grants,
        active_customers_7d=t.active7,
    )


@router.get("/customers", response_model=list[Customer])
def customers(ctx: Ctx, q: Annotated[str | None, Query(max_length=200)] = None) -> list[Customer]:
    where, params = "", {}
    if q:
        where = "WHERE o.name ILIKE :q "
        params["q"] = "%" + q.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_") + "%"
    rows = ctx.db.execute(text(CUSTOMERS + where + "ORDER BY lower(o.name) LIMIT 500"), params)
    return [_customer(r) for r in rows.all()]


@router.get("/customers/{org_id}", response_model=Customer)
def customer(org_id: uuid.UUID, ctx: Ctx) -> Customer:
    row = ctx.db.execute(text(CUSTOMERS + "WHERE o.id = :o"), {"o": org_id}).one_or_none()
    if row is None:
        raise problem(404, "not_found")
    return _customer(row)


@router.put("/customers/{org_id}/contract", response_model=Customer)
def put_contract(org_id: uuid.UUID, body: ContractPut, ctx: Ctx) -> Customer:
    """Commercial state only. It never changes who can access the organization (OWN-02)."""
    db = ctx.db
    if db.execute(text("SELECT 1 FROM organization WHERE id = :o"), {"o": org_id}).first() is None:
        raise problem(404, "not_found")
    current = db.execute(
        text("SELECT version, status FROM customer_contract WHERE org_id = :o"), {"o": org_id}
    ).one_or_none()
    if (current.version if current else 0) != body.base_version:
        raise problem(409, "version_conflict")
    values = {
        "o": org_id,
        "s": body.status,
        "p": body.plan,
        "a": body.starts_on,
        "e": body.ends_on,
        "n": body.notes,
        "u": ctx.user_id,
    }
    if current is None:
        db.execute(
            text(
                "INSERT INTO customer_contract (org_id, status, plan, starts_on, ends_on, notes, "
                "updated_by) VALUES (:o, :s, :p, :a, :e, :n, :u)"
            ),
            values,
        )
    else:
        db.execute(
            text(
                "UPDATE customer_contract SET status = :s, plan = :p, starts_on = :a, "
                "ends_on = :e, notes = :n, updated_by = :u, updated_at = now(), "
                "version = version + 1 WHERE org_id = :o AND version = :v"
            ),
            {**values, "v": body.base_version},
        )
    record(
        db,
        ctx.user_id,
        "contract.update",
        f"org:{org_id}",
        {"from": current.status if current else None, "to": body.status, "plan": body.plan},
    )
    return customer(org_id, ctx)


@router.put("/customers/{org_id}/entitlements", response_model=Customer)
def put_entitlements(org_id: uuid.UUID, body: EntitlementPut, ctx: Ctx) -> Customer:
    """Limits of the customer's plan. Lowering a limit never disables what is already on."""
    db = ctx.db
    if db.execute(text("SELECT 1 FROM organization WHERE id = :o"), {"o": org_id}).first() is None:
        raise problem(404, "not_found")
    current = db.execute(
        text("SELECT version, max_code_repositories FROM org_entitlement WHERE org_id = :o"),
        {"o": org_id},
    ).one_or_none()
    if (current.version if current else 0) != body.base_version:
        raise problem(409, "version_conflict")
    if current is None:
        db.execute(
            text(
                "INSERT INTO org_entitlement (org_id, max_code_repositories, updated_by) "
                "VALUES (:o, :m, :u)"
            ),
            {"o": org_id, "m": body.max_code_repositories, "u": ctx.user_id},
        )
    else:
        db.execute(
            text(
                "UPDATE org_entitlement SET max_code_repositories = :m, updated_by = :u, "
                "updated_at = now(), version = version + 1 WHERE org_id = :o AND version = :v"
            ),
            {
                "o": org_id,
                "m": body.max_code_repositories,
                "u": ctx.user_id,
                "v": body.base_version,
            },
        )
    record(
        db,
        ctx.user_id,
        "entitlement.update",
        f"org:{org_id}",
        {
            "max_code_repositories": {
                "from": current.max_code_repositories if current else 1,
                "to": body.max_code_repositories,
            }
        },
    )
    return customer(org_id, ctx)


@router.get("/staff", response_model=list[StaffOut])
def staff(ctx: Ctx) -> list[StaffOut]:
    rows = ctx.db.execute(
        text(
            "SELECT r.user_id, u.email, r.role, r.granted_by, r.granted_at FROM platform_role r "
            "JOIN app_user u ON u.id = r.user_id WHERE r.revoked_at IS NULL "
            "ORDER BY r.role, lower(u.email)"
        )
    ).all()
    return [StaffOut(**r._mapping) for r in rows]


@router.post("/staff", response_model=StaffOut, status_code=201)
def add_staff(body: StaffCreate, ctx: Ctx) -> StaffOut:
    db = ctx.db
    uid = db.execute(text("SELECT acp_find_user(:e)"), {"e": str(body.email)}).scalar_one()
    if uid is None:
        raise problem(422, "user_not_found")  # the person must sign in once first
    exists = db.execute(
        text("SELECT 1 FROM platform_role WHERE user_id = :u AND role = :r AND revoked_at IS NULL"),
        {"u": uid, "r": body.role},
    ).first()
    if exists:
        raise problem(409, "already_granted")
    db.execute(
        text("INSERT INTO platform_role (user_id, role, granted_by) VALUES (:u, :r, :by)"),
        {"u": uid, "r": body.role, "by": str(ctx.user_id)},
    )
    record(db, ctx.user_id, "staff.grant", f"user:{uid}", {"role": body.role})
    row = db.execute(
        text(
            "SELECT r.user_id, u.email, r.role, r.granted_by, r.granted_at FROM platform_role r "
            "JOIN app_user u ON u.id = r.user_id WHERE r.user_id = :u AND r.role = :r "
            "AND r.revoked_at IS NULL"
        ),
        {"u": uid, "r": body.role},
    ).one()
    return StaffOut(**row._mapping)


@router.delete("/staff/{user_id}/{role}", status_code=204)
def remove_staff(user_id: uuid.UUID, role: PlatformRole, ctx: Ctx) -> None:
    if role == "platform_owner":
        raise problem(403, "owner_via_cli_only")
    done = ctx.db.execute(
        text(
            "UPDATE platform_role SET revoked_at = now(), revoked_by = :by WHERE user_id = :u "
            "AND role = :r AND revoked_at IS NULL RETURNING user_id"
        ),
        {"u": user_id, "r": role, "by": str(ctx.user_id)},
    ).scalar_one_or_none()
    if done is None:
        raise problem(404, "not_found")
    record(ctx.db, ctx.user_id, "staff.revoke", f"user:{user_id}", {"role": role})


@router.get("/portfolio", response_model=list[PortfolioOut])
def portfolio(ctx: Ctx) -> list[PortfolioOut]:
    """Which consultant serves which customer, and until when. No customer data."""
    rows = ctx.db.execute(
        text(
            "SELECT g.id AS grant_id, g.org_id, o.name AS customer, u.email AS consultant_email, "
            "g.role, g.created_at, g.expires_at FROM consultant_grant g "
            "JOIN organization o ON o.id = g.org_id JOIN app_user u ON u.id = g.user_id "
            "WHERE g.revoked_at IS NULL AND g.expires_at > now() ORDER BY g.expires_at"
        )
    ).all()
    return [PortfolioOut(**r._mapping) for r in rows]


@router.get("/audit", response_model=list[PlatformAudit])
def platform_audit(
    ctx: Ctx, limit: Annotated[int, Query(ge=1, le=200)] = 100
) -> list[PlatformAudit]:
    rows = ctx.db.execute(
        text(
            "SELECT id, actor, action, target, detail, occurred_at FROM platform_audit_event "
            "ORDER BY id DESC LIMIT :l"
        ),
        {"l": limit},
    ).all()
    return [PlatformAudit(**r._mapping) for r in rows]
