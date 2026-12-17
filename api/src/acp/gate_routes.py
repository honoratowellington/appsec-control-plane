"""Merge gate (ADR-0022): the customer's CI asks, on a pull request, whether the report breaks
the effective policy of the repository.

- Rules in "monitor" mode are reported and never fail the check.
- Rules in "enforce" mode make the answer `block`; the workflow then exits non-zero and the
  required status check in the customer's branch protection stops the merge.
- A `pass` is never an authorization: the report comes from the customer's CI and is not
  attested (ADR-0008). The gate can only make a merge harder, never easier.
- Nothing about findings, scans or the default branch view changes here.
"""

import json
import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from acp import audit, sarif
from acp.code_routes import _branch, _commit, _ingest_session, _parse, read_report
from acp.deps import OrgContext, problem, require
from acp.inventory_routes import ASSET_SCOPE, _scope
from acp.policy_routes import gate_contexts
from acp.policy_rules import GateFinding, GateHit, evaluate
from acp.rbac import Perm

ingest_router = APIRouter(prefix="/v1/ingest", tags=["ingest"])
router = APIRouter(prefix="/v1/orgs/{org_id}", tags=["code"])

MAX_ITEMS = 50  # per check, kept in the record and in the answer


class GateItem(BaseModel):
    mode: Literal["monitor", "enforce"]
    module: str
    severity: sarif.Severity
    rule_id: str
    title: str
    path: str
    start_line: int | None
    system: str | None


class GateRun(BaseModel):
    id: uuid.UUID
    tool: str
    decision: Literal["pass", "block"]
    results_total: int
    blocking_count: int
    monitor_count: int
    items: list[GateItem]


class GateResult(BaseModel):
    decision: Literal["pass", "block"]
    branch: str
    runs: list[GateRun]
    summary: str
    # A pass is not an authorization (ADR-0008): the gate can only block.
    merge_authorization: Literal["disabled"] = "disabled"


class GateCheckOut(BaseModel):
    id: uuid.UUID
    asset_name: str
    tool: str
    branch: str
    commit_sha: str | None
    decision: Literal["pass", "block"]
    results_total: int
    blocking_count: int
    monitor_count: int
    items: list[GateItem]
    received_at: datetime


def _item(hit: GateHit) -> GateItem:
    f = hit.finding
    return GateItem(
        mode=hit.mode,
        module=f.module,
        severity=f.severity,  # type: ignore[arg-type]
        rule_id=f.rule_id,
        title=f.title,
        path=f.path,
        start_line=f.start_line,
        system=hit.system_name,
    )


def _known(db: Session, asset_id: uuid.UUID, tool: str) -> tuple[set[str], set[str]]:
    """Fingerprints open on the default branch, and those triaged as not to be fixed."""
    rows = db.execute(
        text(
            "SELECT fingerprint, status FROM finding WHERE asset_id = :a AND tool = :t "
            "AND status <> 'fixed'"
        ),
        {"a": asset_id, "t": tool},
    ).all()
    return (
        {r.fingerprint for r in rows if r.status == "open"},
        {r.fingerprint for r in rows if r.status in ("accepted_risk", "false_positive")},
    )


def _summary(decision: str, branch: str, runs: list[GateRun]) -> str:
    blocking = sum(r.blocking_count for r in runs)
    monitor = sum(r.monitor_count for r in runs)
    lines = [
        f"AppSec Control Plane: {'BLOQUEADO' if decision == 'block' else 'ok'} "
        f"(branch alvo {branch}; {blocking} bloqueando, {monitor} só monitor)"
    ]
    for r in runs:
        for i in r.items:
            where = f"{i.path}:{i.start_line}" if i.start_line else i.path
            tag = "BLOQUEIA" if i.mode == "enforce" else "monitor"
            lines.append(f"- [{tag}] {i.severity.upper()} {r.tool} {i.rule_id} {where}")
    return "\n".join(lines)


@ingest_router.post("/gate", response_model=GateResult)
def gate(
    auth: Annotated[tuple[Session, Any], Depends(_ingest_session, scope="function")],
    report: Annotated[Any, Depends(read_report)],
    branch: Annotated[str, Query(min_length=1, max_length=250)],
    commit: Annotated[str | None, Query(max_length=64)] = None,
) -> GateResult:
    """Evaluate one SARIF report from a pull request. `branch` is the TARGET branch.

    Authorization: Bearer acp_ing_... (same write-only token as /v1/ingest/sarif).
    """
    db, (token, repo) = auth
    try:
        target = _branch(branch)
    except ValueError:
        raise problem(422, "ref_invalid") from None
    sha = _commit(commit)
    runs = _parse(report)
    contexts = gate_contexts(db, token.org_id, repo.asset_id)
    actor = f"ingest_token:{token.id}"
    out: list[GateRun] = []
    for run in runs:
        known_open, triaged = _known(db, repo.asset_id, run.tool)
        findings = [
            GateFinding(
                f.fingerprint, f.category, f.severity, f.rule_id, f.title, f.path, f.start_line
            )
            for f in {x.fingerprint: x for x in run.findings}.values()
        ]
        hits = evaluate(findings, contexts, target, known_open, triaged)
        # Blocking first, then by severity, so a capped list still shows what matters.
        hits.sort(key=lambda h: (h.mode != "enforce", sarif.SEVERITIES.index(h.finding.severity)))
        blocking = sum(1 for h in hits if h.mode == "enforce")
        items = [_item(h) for h in hits[:MAX_ITEMS]]
        decision: Literal["pass", "block"] = "block" if blocking else "pass"
        gid = uuid.uuid4()
        db.execute(
            text(
                "INSERT INTO gate_check (id, org_id, code_repository_id, asset_id, tool, "
                "tool_version, branch, commit_sha, decision, results_total, blocking_count, "
                "monitor_count, items, actor) VALUES (:id, :o, :r, :a, :t, :tv, :b, :sha, :d, "
                ":total, :blk, :mon, CAST(:items AS jsonb), :actor)"
            ),
            {
                "id": gid,
                "o": token.org_id,
                "r": repo.id,
                "a": repo.asset_id,
                "t": run.tool,
                "tv": run.tool_version,
                "b": target,
                "sha": sha,
                "d": decision,
                "total": len(findings),
                "blk": blocking,
                "mon": len(hits) - blocking,
                "items": json.dumps([i.model_dump() for i in items]),
                "actor": actor,
            },
        )
        out.append(
            GateRun(
                id=gid,
                tool=run.tool,
                decision=decision,
                results_total=len(findings),
                blocking_count=blocking,
                monitor_count=len(hits) - blocking,
                items=items,
            )
        )
    overall: Literal["pass", "block"] = (
        "block" if any(r.decision == "block" for r in out) else "pass"
    )
    if overall == "block":
        # Passing checks stay in gate_check only; a block is a security decision worth auditing.
        audit.record(
            db,
            token.org_id,
            actor,
            "code.gate_block",
            str(repo.id),
            {
                "branch": target,
                "commit": sha,
                "runs": [
                    {"tool": r.tool, "blocking": r.blocking_count, "monitor": r.monitor_count}
                    for r in out
                ],
            },
        )
    return GateResult(
        decision=overall, branch=target, runs=out, summary=_summary(overall, target, out)
    )


@router.get("/code/gate-checks", response_model=list[GateCheckOut])
def list_gate_checks(
    ctx: Annotated[OrgContext, Depends(require(Perm.FINDING_READ))],
    decision: Literal["pass", "block"] | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 30,
) -> list[GateCheckOut]:
    """Recent pull request checks, newest first, within the caller's scope."""
    where = ASSET_SCOPE
    params: dict[str, Any] = {**_scope(ctx), "lim": limit}
    if decision:
        where += " AND g.decision = :d"
        params["d"] = decision
    rows = ctx.db.execute(
        text(
            "SELECT g.id, a.name AS asset_name, g.tool, g.branch, g.commit_sha, g.decision, "
            "g.results_total, g.blocking_count, g.monitor_count, g.items, g.received_at "
            "FROM gate_check g JOIN asset a ON a.id = g.asset_id WHERE g.org_id = :o"
            + where
            + " ORDER BY g.received_at DESC, g.id LIMIT :lim"
        ),
        params,
    ).all()
    return [GateCheckOut(**r._mapping) for r in rows]
