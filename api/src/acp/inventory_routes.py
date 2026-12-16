"""Systems and asset inventory (AST-01..06) with developer scope (IAM-03)."""

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import text

from acp import audit
from acp.deps import OrgContext, problem, require
from acp.rbac import Perm, scope_limited

router = APIRouter(prefix="/v1/orgs/{org_id}", tags=["inventory"])

Criticality = Literal["unclassified", "low", "medium", "high", "critical"]
DataClass = Literal["unclassified", "public", "internal", "confidential", "restricted"]
AssetKind = Literal["repository", "component", "application", "api", "workload"]
Provider = Literal["manual", "github", "gitlab", "azure_devops", "bitbucket"]
UNSET: Any = object()


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SystemCreate(Strict):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    criticality: Criticality = "unclassified"
    data_classification: DataClass = "unclassified"
    business_owner_id: uuid.UUID | None = None
    technical_owner_id: uuid.UUID | None = None


class SystemUpdate(Strict):
    version: int = Field(ge=1)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    criticality: Criticality | None = None
    data_classification: DataClass | None = None
    business_owner_id: uuid.UUID | None = UNSET
    technical_owner_id: uuid.UUID | None = UNSET


class Reason(Strict):
    reason: str = Field(min_length=10, max_length=2000)
    version: int = Field(ge=1)


class AssetRef(BaseModel):
    id: uuid.UUID
    name: str
    kind: AssetKind
    status: Literal["active", "retired"]


class SystemOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str
    criticality: Criticality
    data_classification: DataClass
    business_owner_id: uuid.UUID | None
    technical_owner_id: uuid.UUID | None
    business_owner_email: str | None
    technical_owner_email: str | None
    status: Literal["active", "decommissioned"]
    decommissioned_at: datetime | None
    decommission_reason: str | None
    version: int
    asset_count: int


class Assignee(BaseModel):
    user_id: uuid.UUID
    email: str


class SystemDetail(SystemOut):
    assets: list[AssetRef]
    assignees: list[Assignee]


class OwnerEvent(BaseModel):
    owner_kind: Literal["business", "technical"]
    user_id: uuid.UUID | None
    user_email: str | None
    changed_by: uuid.UUID
    changed_by_email: str | None
    changed_at: datetime


class AssetCreate(Strict):
    kind: AssetKind
    name: str = Field(min_length=1, max_length=300)
    provider: Literal["manual"] = "manual"
    external_id: str | None = Field(default=None, min_length=1, max_length=500)
    parent_id: uuid.UUID | None = None
    path: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def component_shape(self) -> "AssetCreate":
        if (self.kind == "component") != (self.parent_id is not None):
            raise ValueError("components require parent_id; other kinds must not set it")
        if self.kind == "component" and not self.path:
            raise ValueError("components require path")
        return self


class AssetUpdate(Strict):
    version: int = Field(ge=1)
    name: str = Field(min_length=1, max_length=300)


class SystemRef(BaseModel):
    id: uuid.UUID
    name: str


class AssetOut(BaseModel):
    id: uuid.UUID
    kind: AssetKind
    provider: Provider
    external_id: str
    name: str
    parent_id: uuid.UUID | None
    path: str | None
    coverage: Literal["not_monitored", "monitored", "stale", "disconnected"]
    status: Literal["active", "retired"]
    retired_at: datetime | None
    retire_reason: str | None
    version: int
    systems: list[SystemRef]


class InventorySummary(BaseModel):
    systems_active: int
    systems_decommissioned: int
    assets_unique: int
    assets_unlinked: int
    assets_shared: int
    systems_unclassified: int


# --- visibility -------------------------------------------------------------------------------

SYSTEM_SCOPE = (
    " AND (NOT :limited OR EXISTS (SELECT 1 FROM system_assignment sa"
    " WHERE sa.system_id = s.id AND sa.user_id = :me))"
)
ASSET_SCOPE = (
    " AND (NOT :limited OR EXISTS (SELECT 1 FROM system_asset l JOIN system_assignment sa"
    " ON sa.system_id = l.system_id AND sa.user_id = :me"
    " WHERE l.unlinked_at IS NULL AND (l.asset_id = a.id OR l.asset_id = a.parent_id)))"
)


def _scope(ctx: OrgContext) -> dict[str, Any]:
    return {"o": ctx.org_id, "limited": scope_limited(ctx.role), "me": ctx.user_id}


def _system_rows(ctx: OrgContext, where: str = "", **params: Any) -> list[SystemOut]:
    rows = ctx.db.execute(
        text(
            "SELECT s.id, s.name, s.description, s.criticality, s.data_classification, "
            "s.business_owner_id, s.technical_owner_id, s.status, s.decommissioned_at, "
            "s.decommission_reason, s.version, "
            "(SELECT u.email FROM app_user u WHERE u.id = s.business_owner_id) "
            "AS business_owner_email, "
            "(SELECT u.email FROM app_user u WHERE u.id = s.technical_owner_id) "
            "AS technical_owner_email, "
            "(SELECT count(*) FROM system_asset l WHERE l.system_id = s.id "
            " AND l.unlinked_at IS NULL) AS asset_count "
            "FROM system s WHERE s.org_id = :o" + SYSTEM_SCOPE + where + " ORDER BY lower(s.name)"
        ),
        {**_scope(ctx), **params},
    ).all()
    return [SystemOut(**r._mapping) for r in rows]


def _get_system(ctx: OrgContext, system_id: uuid.UUID, lock: bool = False) -> SystemOut:
    rows = _system_rows(ctx, " AND s.id = :sid", sid=system_id)
    if not rows:
        raise problem(404, "not_found")
    if lock:
        ctx.db.execute(text("SELECT 1 FROM system WHERE id = :s FOR UPDATE"), {"s": system_id})
    return rows[0]


def _ensure_member(ctx: OrgContext, user_id: uuid.UUID | None) -> None:
    if user_id is None:
        return
    ok = ctx.db.execute(
        text("SELECT 1 FROM membership WHERE org_id = :o AND user_id = :u AND status = 'active'"),
        {"o": ctx.org_id, "u": user_id},
    ).scalar_one_or_none()
    if ok is None:
        raise problem(422, "owner_not_member")


def _owner_event(ctx: OrgContext, system_id: uuid.UUID, kind: str, user: uuid.UUID | None) -> None:
    ctx.db.execute(
        text(
            "INSERT INTO system_owner_event (org_id, system_id, owner_kind, user_id, changed_by) "
            "VALUES (:o, :s, :k, :u, :by)"
        ),
        {"o": ctx.org_id, "s": system_id, "k": kind, "u": user, "by": ctx.user_id},
    )


# --- systems ----------------------------------------------------------------------------------


@router.get("/inventory/summary", response_model=InventorySummary)
def summary(ctx: Annotated[OrgContext, Depends(require(Perm.SYSTEM_READ))]) -> InventorySummary:
    """Counts unique assets once, even when shared by several systems (AST-03)."""
    p = _scope(ctx)
    s = ctx.db.execute(
        text(
            "SELECT count(*) FILTER (WHERE s.status = 'active') AS active, "
            "count(*) FILTER (WHERE s.status = 'decommissioned') AS decom, "
            "count(*) FILTER (WHERE s.status = 'active' AND (s.criticality = 'unclassified' "
            "  OR s.data_classification = 'unclassified')) AS unclassified "
            "FROM system s WHERE s.org_id = :o" + SYSTEM_SCOPE
        ),
        p,
    ).one()
    a = ctx.db.execute(
        text(
            "SELECT count(*) AS uniq, "
            "count(*) FILTER (WHERE links = 0) AS unlinked, "
            "count(*) FILTER (WHERE links > 1) AS shared FROM ("
            " SELECT a.id, (SELECT count(*) FROM system_asset l "
            "  JOIN system s ON s.id = l.system_id "
            "  WHERE l.asset_id = a.id AND l.unlinked_at IS NULL" + SYSTEM_SCOPE + ") AS links "
            " FROM asset a WHERE a.org_id = :o AND a.status = 'active'" + ASSET_SCOPE + ") x"
        ),
        p,
    ).one()
    return InventorySummary(
        systems_active=s.active,
        systems_decommissioned=s.decom,
        systems_unclassified=s.unclassified,
        assets_unique=a.uniq,
        assets_unlinked=a.unlinked,
        assets_shared=a.shared,
    )


@router.get("/systems", response_model=list[SystemOut])
def list_systems(
    ctx: Annotated[OrgContext, Depends(require(Perm.SYSTEM_READ))],
    status: Literal["active", "decommissioned", "all"] = "active",
    q: Annotated[str | None, Query(max_length=200)] = None,
    unclassified: bool = False,
) -> list[SystemOut]:
    where = "" if status == "all" else " AND s.status = :st"
    if unclassified:
        # Same definition as /inventory/summary's systems_unclassified.
        where += " AND (s.criticality = 'unclassified' OR s.data_classification = 'unclassified')"
    if q:
        where += " AND s.name ILIKE :q"
    pattern = f"%{q.replace('%', r'\%').replace('_', r'\_')}%" if q else None
    return _system_rows(ctx, where, st=status, q=pattern)


@router.post("/systems", response_model=SystemDetail, status_code=201)
def create_system(
    body: SystemCreate, ctx: Annotated[OrgContext, Depends(require(Perm.SYSTEM_MANAGE))]
) -> SystemDetail:
    _ensure_member(ctx, body.business_owner_id)
    _ensure_member(ctx, body.technical_owner_id)
    exists = ctx.db.execute(
        text(
            "SELECT 1 FROM system WHERE org_id = :o AND lower(name) = lower(:n) "
            "AND status = 'active'"
        ),
        {"o": ctx.org_id, "n": body.name},
    ).scalar_one_or_none()
    if exists:
        raise problem(409, "name_taken")
    sid = ctx.db.execute(
        text(
            "INSERT INTO system (org_id, name, description, criticality, data_classification, "
            "business_owner_id, technical_owner_id) VALUES (:o, :n, :d, :c, :dc, :bo, :to) "
            "RETURNING id"
        ),
        {
            "o": ctx.org_id,
            "n": body.name,
            "d": body.description,
            "c": body.criticality,
            "dc": body.data_classification,
            "bo": body.business_owner_id,
            "to": body.technical_owner_id,
        },
    ).scalar_one()
    if body.business_owner_id:
        _owner_event(ctx, sid, "business", body.business_owner_id)
    if body.technical_owner_id:
        _owner_event(ctx, sid, "technical", body.technical_owner_id)
    audit.record(ctx.db, ctx.org_id, ctx.user_id, "system.create", str(sid), {"name": body.name})
    return get_system(sid, ctx)


@router.get("/systems/{system_id}", response_model=SystemDetail)
def get_system(
    system_id: uuid.UUID, ctx: Annotated[OrgContext, Depends(require(Perm.SYSTEM_READ))]
) -> SystemDetail:
    base = _get_system(ctx, system_id)
    assets = ctx.db.execute(
        text(
            "SELECT a.id, a.name, a.kind, a.status FROM system_asset l "
            "JOIN asset a ON a.id = l.asset_id "
            "WHERE l.system_id = :s AND l.unlinked_at IS NULL ORDER BY a.kind, lower(a.name)"
        ),
        {"s": system_id},
    ).all()
    assigned = ctx.db.execute(
        text(
            "SELECT sa.user_id, u.email FROM system_assignment sa "
            "JOIN app_user u ON u.id = sa.user_id WHERE sa.system_id = :s ORDER BY u.email"
        ),
        {"s": system_id},
    ).all()
    return SystemDetail(
        **base.model_dump(),
        assets=[AssetRef(**a._mapping) for a in assets],
        assignees=[Assignee(**a._mapping) for a in assigned],
    )


@router.patch("/systems/{system_id}", response_model=SystemDetail)
def update_system(
    system_id: uuid.UUID,
    body: SystemUpdate,
    ctx: Annotated[OrgContext, Depends(require(Perm.SYSTEM_MANAGE))],
) -> SystemDetail:
    current = _get_system(ctx, system_id, lock=True)
    if current.version != body.version:
        raise problem(409, "version_conflict")
    if current.status != "active":
        raise problem(409, "system_decommissioned")
    changes: dict[str, Any] = {}
    for field in ("name", "description", "criticality", "data_classification"):
        value = getattr(body, field)
        if value is not None and value != getattr(current, field):
            changes[field] = value
    for field, kind in (("business_owner_id", "business"), ("technical_owner_id", "technical")):
        value = getattr(body, field)
        if value is not UNSET and value != getattr(current, field):
            _ensure_member(ctx, value)
            changes[field] = value
            _owner_event(ctx, system_id, kind, value)
    if changes:
        sets = ", ".join(f"{k} = :{k}" for k in changes)  # keys from a fixed allowlist above
        ctx.db.execute(
            text(
                f"UPDATE system SET {sets}, updated_at = now(), version = version + 1 "
                "WHERE id = :sid"
            ),
            {**changes, "sid": system_id},
        )
        audit.record(
            ctx.db,
            ctx.org_id,
            ctx.user_id,
            "system.update",
            str(system_id),
            {k: str(v) if isinstance(v, uuid.UUID) else v for k, v in changes.items()},
        )
    return get_system(system_id, ctx)


@router.post("/systems/{system_id}/decommission", response_model=SystemDetail)
def decommission_system(
    system_id: uuid.UUID,
    body: Reason,
    ctx: Annotated[OrgContext, Depends(require(Perm.SYSTEM_MANAGE))],
) -> SystemDetail:
    """Records a retirement. It never marks anything fixed nor changes asset coverage (AST-06)."""
    current = _get_system(ctx, system_id, lock=True)
    if current.version != body.version:
        raise problem(409, "version_conflict")
    if current.status != "active":
        raise problem(409, "system_decommissioned")
    ctx.db.execute(
        text(
            "UPDATE system SET status = 'decommissioned', decommissioned_at = now(), "
            "decommission_reason = :r, updated_at = now(), version = version + 1 WHERE id = :s"
        ),
        {"r": body.reason, "s": system_id},
    )
    audit.record(
        ctx.db,
        ctx.org_id,
        ctx.user_id,
        "system.decommission",
        str(system_id),
        {"reason": body.reason},
    )
    return get_system(system_id, ctx)


@router.get("/systems/{system_id}/owners/history", response_model=list[OwnerEvent])
def owner_history(
    system_id: uuid.UUID, ctx: Annotated[OrgContext, Depends(require(Perm.SYSTEM_READ))]
) -> list[OwnerEvent]:
    _get_system(ctx, system_id)
    rows = ctx.db.execute(
        text(
            "SELECT e.owner_kind, e.user_id, u.email AS user_email, e.changed_by, "
            "c.email AS changed_by_email, e.changed_at FROM system_owner_event e "
            "LEFT JOIN app_user u ON u.id = e.user_id LEFT JOIN app_user c ON c.id = e.changed_by "
            "WHERE e.system_id = :s ORDER BY e.changed_at, e.id"
        ),
        {"s": system_id},
    ).all()
    return [OwnerEvent(**r._mapping) for r in rows]


@router.put("/systems/{system_id}/assets/{asset_id}", status_code=204)
def link_asset(
    system_id: uuid.UUID,
    asset_id: uuid.UUID,
    ctx: Annotated[OrgContext, Depends(require(Perm.SYSTEM_MANAGE))],
) -> Response:
    system = _get_system(ctx, system_id)
    if system.status != "active":
        raise problem(409, "system_decommissioned")
    asset = _get_asset(ctx, asset_id)
    if asset.status != "active":
        raise problem(409, "asset_retired")
    inserted = ctx.db.execute(
        text(
            "INSERT INTO system_asset (org_id, system_id, asset_id, linked_by) "
            "VALUES (:o, :s, :a, :u) ON CONFLICT DO NOTHING RETURNING id"
        ),
        {"o": ctx.org_id, "s": system_id, "a": asset_id, "u": ctx.user_id},
    ).scalar_one_or_none()
    if inserted is not None:
        audit.record(
            ctx.db,
            ctx.org_id,
            ctx.user_id,
            "system.asset_link",
            str(system_id),
            {"asset_id": str(asset_id)},
        )
    return Response(status_code=204)


@router.delete("/systems/{system_id}/assets/{asset_id}", status_code=204)
def unlink_asset(
    system_id: uuid.UUID,
    asset_id: uuid.UUID,
    ctx: Annotated[OrgContext, Depends(require(Perm.SYSTEM_MANAGE))],
) -> Response:
    _get_system(ctx, system_id)
    done = ctx.db.execute(
        text(
            "UPDATE system_asset SET unlinked_at = now(), unlinked_by = :u "
            "WHERE system_id = :s AND asset_id = :a AND unlinked_at IS NULL RETURNING id"
        ),
        {"u": ctx.user_id, "s": system_id, "a": asset_id},
    ).scalar_one_or_none()
    if done is None:
        raise problem(404, "not_found")
    audit.record(
        ctx.db,
        ctx.org_id,
        ctx.user_id,
        "system.asset_unlink",
        str(system_id),
        {"asset_id": str(asset_id)},
    )
    return Response(status_code=204)


@router.put("/systems/{system_id}/assignments/{user_id}", status_code=204)
def assign_user(
    system_id: uuid.UUID,
    user_id: uuid.UUID,
    ctx: Annotated[OrgContext, Depends(require(Perm.SYSTEM_MANAGE))],
) -> Response:
    _get_system(ctx, system_id)
    _ensure_member(ctx, user_id)
    inserted = ctx.db.execute(
        text(
            "INSERT INTO system_assignment (org_id, system_id, user_id, assigned_by) "
            "VALUES (:o, :s, :u, :by) ON CONFLICT DO NOTHING RETURNING user_id"
        ),
        {"o": ctx.org_id, "s": system_id, "u": user_id, "by": ctx.user_id},
    ).scalar_one_or_none()
    if inserted is not None:
        audit.record(
            ctx.db,
            ctx.org_id,
            ctx.user_id,
            "system.assign",
            str(system_id),
            {"user_id": str(user_id)},
        )
    return Response(status_code=204)


@router.delete("/systems/{system_id}/assignments/{user_id}", status_code=204)
def unassign_user(
    system_id: uuid.UUID,
    user_id: uuid.UUID,
    ctx: Annotated[OrgContext, Depends(require(Perm.SYSTEM_MANAGE))],
) -> Response:
    _get_system(ctx, system_id)
    done = ctx.db.execute(
        text(
            "DELETE FROM system_assignment WHERE system_id = :s AND user_id = :u RETURNING user_id"
        ),
        {"s": system_id, "u": user_id},
    ).scalar_one_or_none()
    if done is None:
        raise problem(404, "not_found")
    audit.record(
        ctx.db,
        ctx.org_id,
        ctx.user_id,
        "system.unassign",
        str(system_id),
        {"user_id": str(user_id)},
    )
    return Response(status_code=204)


# --- assets -----------------------------------------------------------------------------------


def _asset_rows(ctx: OrgContext, where: str = "", **params: Any) -> list[AssetOut]:
    rows = ctx.db.execute(
        text(
            "SELECT a.id, a.kind, a.provider, a.external_id, a.name, a.parent_id, a.path, "
            "a.coverage, a.status, a.retired_at, a.retire_reason, a.version, "
            "COALESCE((SELECT json_agg(json_build_object('id', s.id, 'name', s.name) "
            "  ORDER BY lower(s.name)) FROM system_asset l JOIN system s ON s.id = l.system_id "
            "  WHERE l.asset_id = a.id AND l.unlinked_at IS NULL"
            + SYSTEM_SCOPE
            + "), '[]') AS systems "
            "FROM asset a WHERE a.org_id = :o"
            + ASSET_SCOPE
            + where
            + " ORDER BY a.kind, lower(a.name) LIMIT :lim"
        ),
        {"lim": 500, **_scope(ctx), **params},
    ).all()
    return [AssetOut(**r._mapping) for r in rows]


def _get_asset(ctx: OrgContext, asset_id: uuid.UUID) -> AssetOut:
    rows = _asset_rows(ctx, " AND a.id = :aid", aid=asset_id)
    if not rows:
        raise problem(404, "not_found")
    return rows[0]


@router.get("/assets", response_model=list[AssetOut])
def list_assets(
    ctx: Annotated[OrgContext, Depends(require(Perm.ASSET_READ))],
    kind: AssetKind | None = None,
    status: Literal["active", "retired", "all"] = "active",
    unlinked: bool = False,
    q: Annotated[str | None, Query(max_length=200)] = None,
) -> list[AssetOut]:
    where = ""
    params: dict[str, str] = {}
    if kind:
        where += " AND a.kind = :kind"
        params["kind"] = kind
    if status != "all":
        where += " AND a.status = :st"
        params["st"] = status
    if unlinked:
        where += (
            " AND NOT EXISTS (SELECT 1 FROM system_asset l WHERE l.asset_id = a.id "
            "AND l.unlinked_at IS NULL)"
        )
    if q:
        where += " AND (a.name ILIKE :q OR a.external_id ILIKE :q)"
        params["q"] = f"%{q.replace('%', r'\%').replace('_', r'\_')}%"
    return _asset_rows(ctx, where, **params)


@router.post("/assets", response_model=AssetOut, status_code=201)
def create_asset(
    body: AssetCreate, ctx: Annotated[OrgContext, Depends(require(Perm.ASSET_MANAGE))]
) -> AssetOut:
    external_id = body.external_id
    if body.parent_id is not None:
        parent = _get_asset(ctx, body.parent_id)
        if parent.kind != "repository":
            raise problem(422, "parent_not_repository")
        external_id = external_id or f"{parent.external_id}#{body.path}"
    external_id = external_id or f"manual:{body.kind}:{body.name.lower()}"
    aid = ctx.db.execute(
        text(
            "INSERT INTO asset (org_id, kind, provider, external_id, name, parent_id, path) "
            "VALUES (:o, :k, :p, :e, :n, :pa, :path) "
            "ON CONFLICT (org_id, provider, external_id) DO NOTHING RETURNING id"
        ),
        {
            "o": ctx.org_id,
            "k": body.kind,
            "p": body.provider,
            "e": external_id,
            "n": body.name,
            "pa": body.parent_id,
            "path": body.path,
        },
    ).scalar_one_or_none()
    if aid is None:
        raise problem(409, "asset_exists")
    audit.record(
        ctx.db,
        ctx.org_id,
        ctx.user_id,
        "asset.create",
        str(aid),
        {"kind": body.kind, "external_id": external_id},
    )
    return _get_asset(ctx, aid)


@router.patch("/assets/{asset_id}", response_model=AssetOut)
def update_asset(
    asset_id: uuid.UUID,
    body: AssetUpdate,
    ctx: Annotated[OrgContext, Depends(require(Perm.ASSET_MANAGE))],
) -> AssetOut:
    """Renames keep the stable external_id, so history stays attached (AST-02)."""
    current = _get_asset(ctx, asset_id)
    if current.version != body.version:
        raise problem(409, "version_conflict")
    ctx.db.execute(
        text("UPDATE asset SET name = :n, updated_at = now(), version = version + 1 WHERE id = :a"),
        {"n": body.name, "a": asset_id},
    )
    audit.record(
        ctx.db,
        ctx.org_id,
        ctx.user_id,
        "asset.rename",
        str(asset_id),
        {"from": current.name, "to": body.name},
    )
    return _get_asset(ctx, asset_id)


@router.post("/assets/{asset_id}/retire", response_model=AssetOut)
def retire_asset(
    asset_id: uuid.UUID,
    body: Reason,
    ctx: Annotated[OrgContext, Depends(require(Perm.ASSET_MANAGE))],
) -> AssetOut:
    current = _get_asset(ctx, asset_id)
    if current.version != body.version:
        raise problem(409, "version_conflict")
    if current.status != "active":
        raise problem(409, "asset_retired")
    ctx.db.execute(
        text(
            "UPDATE asset SET status = 'retired', retired_at = now(), retire_reason = :r, "
            "updated_at = now(), version = version + 1 WHERE id = :a"
        ),
        {"r": body.reason, "a": asset_id},
    )
    audit.record(
        ctx.db, ctx.org_id, ctx.user_id, "asset.retire", str(asset_id), {"reason": body.reason}
    )
    from acp.code_routes import disable_for_asset  # code_routes imports this module

    disable_for_asset(ctx, asset_id, body.reason)
    return _get_asset(ctx, asset_id)
