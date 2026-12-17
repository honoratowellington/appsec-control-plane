"""Findings dashboard: remediation deadlines (SLA), trend and time to fix.

Everything is computed from `finding` and its append-only history `finding_event`, within the
caller's scope (developers see only repositories of their assigned systems).
"""

import uuid
from datetime import date, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import text

from acp import audit, sla
from acp.deps import OrgContext, problem, require
from acp.inventory_routes import ASSET_SCOPE, _scope
from acp.rbac import Perm
from acp.sarif import SEVERITIES

router = APIRouter(prefix="/v1/orgs/{org_id}", tags=["findings"])

DUE_SOON_DAYS = 7


class SlaOut(BaseModel):
    days: sla.SlaDays
    version: int
    default: bool


class SlaPut(BaseModel):
    version: int = Field(ge=0)
    days: sla.SlaDays


class TrendPoint(BaseModel):
    week_start: date
    open: int
    new: int
    fixed: int


class SeverityMetric(BaseModel):
    severity: str
    open: int
    overdue: int
    due_soon: int
    sla_days: int | None
    mean_days_to_fix: float | None
    fixed_in_period: int


class Metrics(BaseModel):
    generated_at: datetime
    weeks: int
    open: int
    overdue: int
    due_soon: int
    # Share of open findings with a deadline that are still within it (None: nothing to measure).
    within_sla_pct: float | None
    new_in_period: int
    fixed_in_period: int
    oldest_open_days: int | None
    by_severity: list[SeverityMetric]
    trend: list[TrendPoint]


def _sla_out(ctx: OrgContext) -> SlaOut:
    days, version, default = sla.days_for(ctx.db, ctx.org_id)
    return SlaOut(days=sla.SlaDays(**days), version=version, default=default)


@router.get("/findings/sla", response_model=SlaOut)
def get_sla(ctx: Annotated[OrgContext, Depends(require(Perm.FINDING_READ))]) -> SlaOut:
    return _sla_out(ctx)


@router.put("/findings/sla", response_model=SlaOut)
def put_sla(
    body: SlaPut, ctx: Annotated[OrgContext, Depends(require(Perm.FINDING_TRIAGE))]
) -> SlaOut:
    current = _sla_out(ctx)
    if current.version != body.version:
        raise problem(409, "version_conflict")
    values = {f"{s}_days": getattr(body.days, s) for s in SEVERITIES}
    cols = ", ".join(values)
    if current.version == 0:
        ctx.db.execute(
            text(
                f"INSERT INTO finding_sla (org_id, {cols}, updated_by) "  # noqa: S608 - fixed names
                f"VALUES (:o, {', '.join(':' + c for c in values)}, :u)"
            ),
            {"o": ctx.org_id, "u": ctx.user_id, **values},
        )
    else:
        ctx.db.execute(
            text(
                "UPDATE finding_sla SET "  # noqa: S608 - fixed column names
                + ", ".join(f"{c} = :{c}" for c in values)
                + ", version = version + 1, updated_by = :u, updated_at = now() "
                "WHERE org_id = :o AND version = :v"
            ),
            {"o": ctx.org_id, "u": ctx.user_id, "v": body.version, **values},
        )
    audit.record(
        ctx.db,
        ctx.org_id,
        ctx.user_id,
        "finding.sla_update",
        str(ctx.org_id),
        {"from": current.days.model_dump(), "to": body.days.model_dump()},
    )
    return _sla_out(ctx)


@router.get("/findings/metrics", response_model=Metrics)
def metrics(
    ctx: Annotated[OrgContext, Depends(require(Perm.FINDING_READ))],
    weeks: Annotated[int, Query(ge=4, le=52)] = 12,
    system_id: uuid.UUID | None = None,
) -> Metrics:
    days, _, _ = sla.days_for(ctx.db, ctx.org_id)
    p: dict[str, Any] = {**_scope(ctx), **sla.params(days), "weeks": weeks, "soon": DUE_SOON_DAYS}
    scope = ASSET_SCOPE
    if system_id:
        scope += (
            " AND EXISTS (SELECT 1 FROM system_asset l WHERE l.asset_id = f.asset_id "
            "AND l.system_id = :sid AND l.unlinked_at IS NULL)"
        )
        p["sid"] = system_id
    base = "FROM finding f JOIN asset a ON a.id = f.asset_id WHERE f.org_id = :o" + scope
    period = "date_trunc('week', now()) - make_interval(weeks => :weeks - 1)"
    sev_rows = ctx.db.execute(
        text(
            f"SELECT f.severity, "  # noqa: S608 - fragments are constants
            f"count(*) FILTER (WHERE f.status = 'open') AS open, "
            f"count(*) FILTER (WHERE ({sla.DUE_SQL}) < now()) AS overdue, "
            f"count(*) FILTER (WHERE ({sla.DUE_SQL}) >= now() "
            f"  AND ({sla.DUE_SQL}) < now() + make_interval(days => :soon)) AS due_soon, "
            f"count(*) FILTER (WHERE f.status = 'fixed' AND f.fixed_at >= {period}) AS fixed, "
            f"avg(EXTRACT(EPOCH FROM f.fixed_at - f.first_seen_at) / 86400) "
            f"  FILTER (WHERE f.status = 'fixed' AND f.fixed_at >= {period}) AS mttr, "
            f"max(EXTRACT(EPOCH FROM now() - f.first_seen_at) / 86400) "
            f"  FILTER (WHERE f.status = 'open') AS oldest "
            f"{base} GROUP BY f.severity"
        ),
        p,
    ).all()
    by = {r.severity: r for r in sev_rows}
    by_severity = [
        SeverityMetric(
            severity=s,
            open=by[s].open if s in by else 0,
            overdue=by[s].overdue if s in by else 0,
            due_soon=by[s].due_soon if s in by else 0,
            sla_days=days[s],
            mean_days_to_fix=round(float(by[s].mttr), 1)
            if s in by and by[s].mttr is not None
            else None,
            fixed_in_period=by[s].fixed if s in by else 0,
        )
        for s in SEVERITIES
    ]
    trend_rows = ctx.db.execute(
        text(
            f"WITH w AS (SELECT gs AS start, LEAST(gs + interval '1 week', now()) AS stop "  # noqa: S608 - constant fragments
            f"  FROM generate_series({period}, date_trunc('week', now()), interval '1 week') gs) "
            "SELECT w.start::date AS week_start, "
            "(SELECT count(*) FROM finding f JOIN asset a ON a.id = f.asset_id "
            " WHERE f.org_id = :o" + scope + " AND (SELECT e.to_status FROM finding_event e "
            "  WHERE e.finding_id = f.id AND e.occurred_at < w.stop "
            "  ORDER BY e.occurred_at DESC, e.id DESC LIMIT 1) = 'open') AS open, "
            "(SELECT count(*) FROM finding_event e JOIN finding f ON f.id = e.finding_id "
            " JOIN asset a ON a.id = f.asset_id WHERE e.org_id = :o" + scope + " "
            " AND e.kind IN ('detected', 'reopened') AND e.occurred_at >= w.start "
            " AND e.occurred_at < w.stop) AS new, "
            "(SELECT count(*) FROM finding_event e JOIN finding f ON f.id = e.finding_id "
            " JOIN asset a ON a.id = f.asset_id WHERE e.org_id = :o" + scope + " "
            " AND e.kind = 'fixed' AND e.occurred_at >= w.start AND e.occurred_at < w.stop) "
            " AS fixed "
            "FROM w ORDER BY w.start"
        ),
        p,
    ).all()
    trend = [TrendPoint(**r._mapping) for r in trend_rows]
    with_deadline = sum(m.open for m in by_severity if m.sla_days is not None)
    overdue = sum(m.overdue for m in by_severity)
    oldest = max((float(r.oldest) for r in sev_rows if r.oldest is not None), default=None)
    return Metrics(
        generated_at=datetime.now().astimezone(),
        weeks=weeks,
        open=sum(m.open for m in by_severity),
        overdue=overdue,
        due_soon=sum(m.due_soon for m in by_severity),
        within_sla_pct=round(100 * (with_deadline - overdue) / with_deadline, 1)
        if with_deadline
        else None,
        new_in_period=sum(t.new for t in trend),
        fixed_in_period=sum(t.fixed for t in trend),
        oldest_open_days=int(oldest) if oldest is not None else None,
        by_severity=by_severity,
        trend=trend,
    )
