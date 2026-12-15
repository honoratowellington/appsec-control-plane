"""Global search (UX-04): systems and assets, always within the caller's scope."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import text

from acp.deps import OrgContext, require
from acp.inventory_routes import ASSET_SCOPE, SYSTEM_SCOPE, _scope
from acp.rbac import Perm

router = APIRouter(prefix="/v1/orgs/{org_id}", tags=["search"])
LIMIT = 8


class Hit(BaseModel):
    type: Literal["system", "asset"]
    id: uuid.UUID
    name: str
    detail: str  # system: criticality; asset: external id
    kind: str | None  # asset kind; None for systems
    status: str


class SearchOut(BaseModel):
    query: str
    systems: list[Hit]
    assets: list[Hit]


def _like(q: str) -> str:
    return "%" + q.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_") + "%"


@router.get("/search", response_model=SearchOut)
def search(
    ctx: Annotated[OrgContext, Depends(require(Perm.SYSTEM_READ))],
    q: Annotated[str, Query(min_length=2, max_length=100)],
) -> SearchOut:
    """Developer scope applies exactly as in the lists: nothing outside it is counted or named."""
    term = q.strip()
    params = {**_scope(ctx), "q": _like(term), "lim": LIMIT}
    systems = ctx.db.execute(
        text(
            "SELECT s.id, s.name, s.criticality AS detail, NULL AS kind, s.status FROM system s "
            "WHERE s.org_id = :o AND s.name ILIKE :q" + SYSTEM_SCOPE + " "
            "ORDER BY s.status, lower(s.name) LIMIT :lim"
        ),
        params,
    ).all()
    assets = ctx.db.execute(
        text(
            "SELECT a.id, a.name, a.external_id AS detail, a.kind, a.status "
            "FROM asset a WHERE a.org_id = :o AND (a.name ILIKE :q OR a.external_id ILIKE :q)"
            + ASSET_SCOPE
            + " ORDER BY a.status, lower(a.name) LIMIT :lim"
        ),
        params,
    ).all()
    return SearchOut(
        query=term,
        systems=[Hit(type="system", **r._mapping) for r in systems],
        assets=[Hit(type="asset", **r._mapping) for r in assets],
    )
