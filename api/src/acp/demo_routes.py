"""Synthetic example inventory for a first look at an empty organization (POC).

Everything created here is fictitious and labelled as an example in its name and description,
so it is never mistaken for the customer's real systems. Only an administrator can load it,
only while the organization has no systems and no assets, and the load is audited.
"""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text

from acp import audit
from acp.deps import OrgContext, problem, require
from acp.inventory_routes import (
    AssetCreate,
    SystemCreate,
    create_asset,
    create_system,
    link_asset,
)
from acp.rbac import Perm

router = APIRouter(prefix="/v1/orgs/{org_id}", tags=["demo"])

PREFIX = "Exemplo · "
NOTE = "Dado de exemplo, fictício. Pode ser desativado a qualquer momento."

SYSTEMS = [
    ("Loja online", "critical", "confidential"),
    ("App de pagamentos", "high", "restricted"),
    ("Portal do cliente", "medium", "internal"),
    ("Site institucional", "low", "public"),
    ("Ferramenta interna", "unclassified", "unclassified"),
]
# (kind, name, external_id, systems that use it). The shared API shows an asset counted once.
ASSETS = [
    ("repository", "loja-web", "example:repo/loja-web", [0]),
    ("repository", "pagamentos-api", "example:repo/pagamentos-api", [1]),
    ("api", "API de pedidos", "example:api/pedidos", [0, 2]),
    ("application", "Portal do cliente (web)", "example:app/portal", [2]),
    ("repository", "site", "example:repo/site", [3]),
    ("workload", "worker-relatorios", "example:workload/relatorios", []),
]


class DemoResult(BaseModel):
    systems: int
    assets: int


@router.post("/demo-data", response_model=DemoResult, status_code=201)
def load_demo(ctx: Annotated[OrgContext, Depends(require(Perm.ORG_UPDATE))]) -> DemoResult:
    used = ctx.db.execute(
        text(
            "SELECT EXISTS (SELECT 1 FROM system WHERE org_id = :o) "
            "OR EXISTS (SELECT 1 FROM asset WHERE org_id = :o)"
        ),
        {"o": ctx.org_id},
    ).scalar_one()
    if used:
        raise problem(409, "org_not_empty")
    system_ids = [
        create_system(
            SystemCreate(
                name=PREFIX + name,
                description=NOTE,
                criticality=crit,  # type: ignore[arg-type]
                data_classification=data,  # type: ignore[arg-type]
            ),
            ctx,
        ).id
        for name, crit, data in SYSTEMS
    ]
    for kind, name, external_id, links in ASSETS:
        asset = create_asset(
            AssetCreate(kind=kind, name=PREFIX + name, external_id=external_id),  # type: ignore[arg-type]
            ctx,
        )
        for i in links:
            link_asset(system_ids[i], asset.id, ctx)
    audit.record(ctx.db, ctx.org_id, ctx.user_id, "demo.load", None, {"systems": len(SYSTEMS)})
    return DemoResult(systems=len(SYSTEMS), assets=len(ASSETS))
