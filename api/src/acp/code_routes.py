"""Code analysis (ADR-0021): repositories enabled for analysis, SARIF ingestion and findings.

The customer's CI runs the scanners and sends SARIF with a write-only token bound to one
repository. The platform never clones nor runs code. Imported results are evidence for
triage only: they never authorize a merge (ADR-0008).
"""

import json
import secrets
import uuid
from collections.abc import Iterator
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Query, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from acp import audit, sarif, sla
from acp.db import bind, scoped_session
from acp.deps import OrgContext, engine_dep, problem, require
from acp.inventory_routes import ASSET_SCOPE, _get_asset, _scope
from acp.policy_rules import BRANCH_PATTERN
from acp.rbac import Perm
from acp.tokens import digest

router = APIRouter(prefix="/v1/orgs/{org_id}", tags=["code"])
ingest_router = APIRouter(prefix="/v1/ingest", tags=["ingest"])

TOKEN_PREFIX = "acp_ing_"  # noqa: S105 - public prefix, not a secret
MAX_REPORT_BYTES = 20 * 1024 * 1024
DEFAULT_MAX_REPOSITORIES = 1  # same default as the database (migration 0008)
Status = Literal["open", "fixed", "accepted_risk", "false_positive"]
SEVERITY_RANK = (
    "CASE f.severity WHEN 'critical' THEN 0 WHEN 'high' THEN 1 WHEN 'medium' THEN 2 "
    "WHEN 'low' THEN 3 ELSE 4 END"
)


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def _branch(v: str) -> str:
    v = v.removeprefix("refs/heads/")
    if not BRANCH_PATTERN.match(v) or ".." in v or v.startswith("/") or v.endswith("/") or "*" in v:
        raise ValueError("invalid branch name")
    return v


class RepositoryCreate(Strict):
    asset_id: uuid.UUID
    default_branch: str = Field(default="main", min_length=1, max_length=200)

    _b = field_validator("default_branch")(_branch)


class RepositoryUpdate(Strict):
    version: int = Field(ge=1)
    default_branch: str = Field(min_length=1, max_length=200)

    _b = field_validator("default_branch")(_branch)


class Reason(Strict):
    version: int = Field(ge=1)
    reason: str = Field(min_length=10, max_length=2000)


class TokenInfo(BaseModel):
    prefix: str
    created_at: datetime
    last_used_at: datetime | None


class SystemRef(BaseModel):
    id: uuid.UUID
    name: str


class SeverityCounts(BaseModel):
    critical: int = 0
    high: int = 0
    medium: int = 0
    low: int = 0
    info: int = 0


class RepositoryOut(BaseModel):
    id: uuid.UUID
    asset_id: uuid.UUID
    asset_name: str
    external_id: str
    default_branch: str
    enabled_at: datetime
    last_scan_at: datetime | None
    version: int
    token: TokenInfo | None
    open: SeverityCounts
    systems: list[SystemRef]


class RepositoryWithToken(RepositoryOut):
    # Shown once. Only its SHA-256 is stored.
    ingest_token: str


class CodeSummary(BaseModel):
    max_repositories: int
    repositories_active: int
    open: SeverityCounts
    open_by_category: dict[str, int]
    last_scan_at: datetime | None
    merge_authorization: Literal["disabled"] = "disabled"


class ScanOut(BaseModel):
    id: uuid.UUID
    code_repository_id: uuid.UUID
    asset_name: str
    tool: str
    tool_version: str
    categories: list[str]
    source: Literal["ci", "upload"]
    commit_sha: str | None
    ref: str | None
    results_total: int
    new_count: int
    reopened_count: int
    fixed_count: int
    received_at: datetime


class FindingOut(BaseModel):
    id: uuid.UUID
    asset_id: uuid.UUID
    asset_name: str
    tool: str
    category: sarif.Category
    rule_id: str
    title: str
    severity: sarif.Severity
    path: str
    start_line: int | None
    status: Status
    first_seen_at: datetime
    last_seen_at: datetime
    version: int
    # Remediation deadline (SLA): only for open findings of a severity with a deadline.
    due_at: datetime | None = None


class FindingPage(BaseModel):
    total: int
    items: list[FindingOut]


class FindingEvent(BaseModel):
    kind: Literal["detected", "fixed", "reopened", "triaged"]
    from_status: str | None
    to_status: str
    reason: str | None
    actor: str
    actor_email: str | None
    scan_id: uuid.UUID | None
    occurred_at: datetime


class FindingDetail(FindingOut):
    message: str
    end_line: int | None
    cwe: list[str]
    cve: str | None
    package: str | None
    installed_version: str | None
    fixed_version: str | None
    help_uri: str | None
    fixed_at: datetime | None
    triage_reason: str | None
    triaged_by_email: str | None
    triaged_at: datetime | None
    default_branch: str | None
    systems: list[SystemRef]
    events: list[FindingEvent]


class Triage(Strict):
    version: int = Field(ge=1)
    status: Literal["open", "accepted_risk", "false_positive"]
    reason: str = Field(min_length=10, max_length=2000)


class IngestResult(BaseModel):
    scans: list[ScanOut]
    merge_authorization: Literal["disabled"] = "disabled"


# --- helpers ----------------------------------------------------------------------------------


def _limit(db: Session, org_id: uuid.UUID) -> int:
    value = db.execute(
        text("SELECT max_code_repositories FROM org_entitlement WHERE org_id = :o"), {"o": org_id}
    ).scalar_one_or_none()
    return DEFAULT_MAX_REPOSITORIES if value is None else int(value)


def _active_count(db: Session, org_id: uuid.UUID) -> int:
    return int(
        db.execute(
            text("SELECT count(*) FROM code_repository WHERE org_id = :o AND disabled_at IS NULL"),
            {"o": org_id},
        ).scalar_one()
    )


def _counts(rows: Any) -> SeverityCounts:
    return SeverityCounts(**{r.severity: r.n for r in rows})


REPO_SELECT = (
    "SELECT r.id, r.asset_id, a.name AS asset_name, a.external_id, r.default_branch, "
    "r.enabled_at, r.last_scan_at, r.version, "
    "(SELECT json_build_object('prefix', t.prefix, 'created_at', t.created_at, "
    "  'last_used_at', t.last_used_at) FROM ingest_token t "
    "  WHERE t.code_repository_id = r.id AND t.revoked_at IS NULL) AS token, "
    "(SELECT json_object_agg(x.severity, x.n) FROM (SELECT f.severity, count(*) AS n "
    "  FROM finding f WHERE f.asset_id = r.asset_id AND f.status = 'open' "
    "  GROUP BY f.severity) x) AS open, "
    "COALESCE((SELECT json_agg(json_build_object('id', s.id, 'name', s.name) "
    "  ORDER BY lower(s.name)) FROM system_asset l JOIN system s ON s.id = l.system_id "
    "  WHERE l.asset_id = r.asset_id AND l.unlinked_at IS NULL AND (NOT :limited OR EXISTS "
    "  (SELECT 1 FROM system_assignment sa WHERE sa.system_id = s.id AND sa.user_id = :me))"
    "), '[]') AS systems "
    "FROM code_repository r JOIN asset a ON a.id = r.asset_id "
    "WHERE r.org_id = :o AND r.disabled_at IS NULL" + ASSET_SCOPE
)


def _repo_out(row: Any) -> RepositoryOut:
    m = dict(row._mapping)
    m["open"] = SeverityCounts(**(m["open"] or {}))
    return RepositoryOut(**m)


def _get_repo(ctx: OrgContext, repo_id: uuid.UUID, lock: bool = False) -> RepositoryOut:
    row = ctx.db.execute(
        text(REPO_SELECT + " AND r.id = :rid"), {**_scope(ctx), "rid": repo_id}
    ).one_or_none()
    if row is None:
        raise problem(404, "not_found")
    if lock:
        ctx.db.execute(
            text("SELECT 1 FROM code_repository WHERE id = :r FOR UPDATE"), {"r": repo_id}
        )
    return _repo_out(row)


def _issue_token(db: Session, org_id: uuid.UUID, repo_id: uuid.UUID, user: uuid.UUID) -> str:
    db.execute(
        text(
            "UPDATE ingest_token SET revoked_at = now(), revoked_by = :u "
            "WHERE code_repository_id = :r AND revoked_at IS NULL"
        ),
        {"u": user, "r": repo_id},
    )
    raw = TOKEN_PREFIX + secrets.token_urlsafe(32)
    db.execute(
        text(
            "INSERT INTO ingest_token (org_id, code_repository_id, token_hash, prefix, created_by) "
            "VALUES (:o, :r, :h, :p, :u)"
        ),
        {"o": org_id, "r": repo_id, "h": digest(raw), "p": raw[: len(TOKEN_PREFIX) + 4], "u": user},
    )
    return raw


def disable_for_asset(ctx: OrgContext, asset_id: uuid.UUID, reason: str) -> None:
    """Retiring an asset also stops its code analysis and revokes its token."""
    repo = ctx.db.execute(
        text(
            "UPDATE code_repository SET disabled_at = now(), disabled_by = :u, "
            "disable_reason = :why, version = version + 1 "
            "WHERE asset_id = :a AND disabled_at IS NULL RETURNING id"
        ),
        {"u": ctx.user_id, "why": reason, "a": asset_id},
    ).scalar_one_or_none()
    if repo is not None:
        ctx.db.execute(
            text(
                "UPDATE ingest_token SET revoked_at = now(), revoked_by = :u "
                "WHERE code_repository_id = :r AND revoked_at IS NULL"
            ),
            {"u": ctx.user_id, "r": repo},
        )
        audit.record(
            ctx.db,
            ctx.org_id,
            ctx.user_id,
            "code.repository_disable",
            str(repo),
            {"asset_id": str(asset_id), "reason": reason},
        )


async def read_report(request: Request) -> Any:
    """Read a JSON body of at most MAX_REPORT_BYTES without trusting Content-Length."""
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_REPORT_BYTES:
        raise problem(413, "report_too_large")
    chunks: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > MAX_REPORT_BYTES:
            raise problem(413, "report_too_large")
        chunks.append(chunk)
    try:
        return json.loads(b"".join(chunks))
    except (ValueError, UnicodeDecodeError):
        raise problem(422, "sarif_invalid") from None


def _parse(data: Any) -> list[sarif.Run]:
    try:
        return sarif.parse(data)
    except sarif.SarifError as e:
        raise problem(422, e.code) from None


def _ref(ref: str | None, default_branch: str) -> str | None:
    if ref is None or ref == "":
        return None
    try:
        branch = _branch(ref)
    except ValueError:
        raise problem(422, "ref_invalid") from None
    # Only the default branch is reconciled: a pull request branch must not mark findings fixed.
    if branch != default_branch:
        raise problem(422, "ref_not_default_branch")
    return branch


def _commit(commit: str | None) -> str | None:
    if commit is None or commit == "":
        return None
    commit = commit.lower()
    if not sarif.valid_commit(commit):
        raise problem(422, "commit_invalid")
    return commit


def ingest_run(
    db: Session,
    org_id: uuid.UUID,
    repo_id: uuid.UUID,
    asset_id: uuid.UUID,
    run: sarif.Run,
    *,
    source: Literal["ci", "upload"],
    actor: str,
    commit: str | None,
    ref: str | None,
) -> uuid.UUID:
    """Record one scanner run and reconcile the repository's findings for that tool.

    New fingerprints open findings; fixed ones seen again reopen; anything not fixed that the
    tool no longer reports becomes fixed. Triage (accepted risk, false positive) is kept while
    the finding is still reported.
    """
    existing = {
        r.fingerprint: r
        for r in db.execute(
            text(
                "SELECT id, fingerprint, status FROM finding "
                "WHERE asset_id = :a AND tool = :t FOR UPDATE"
            ),
            {"a": asset_id, "t": run.tool},
        ).all()
    }
    incoming = {f.fingerprint: f for f in run.findings}
    new = [f for fp, f in incoming.items() if fp not in existing]
    seen = [(existing[fp], f) for fp, f in incoming.items() if fp in existing]
    reopened = [(row, f) for row, f in seen if row.status == "fixed"]
    gone = [row for fp, row in existing.items() if fp not in incoming and row.status != "fixed"]

    scan_id = uuid.uuid4()
    db.execute(
        text(
            "INSERT INTO scan (id, org_id, code_repository_id, asset_id, tool, tool_version, "
            "categories, source, actor, commit_sha, ref, results_total, new_count, "
            "reopened_count, fixed_count) VALUES (:id, :o, :r, :a, :t, :tv, :c, :src, :actor, "
            ":sha, :ref, :total, :n, :ro, :fx)"
        ),
        {
            "id": scan_id,
            "o": org_id,
            "r": repo_id,
            "a": asset_id,
            "t": run.tool,
            "tv": run.tool_version,
            "c": run.categories,
            "src": source,
            "actor": actor,
            "sha": commit,
            "ref": ref,
            "total": len(incoming),
            "n": len(new),
            "ro": len(reopened),
            "fx": len(gone),
        },
    )

    def values(f: sarif.Finding) -> dict[str, Any]:
        return {
            "category": f.category,
            "rule_id": f.rule_id,
            "title": f.title,
            "message": f.message,
            "severity": f.severity,
            "path": f.path,
            "start_line": f.start_line,
            "end_line": f.end_line,
            "cwe": list(f.cwe),
            "cve": f.cve,
            "package": f.package,
            "installed_version": f.installed_version,
            "fixed_version": f.fixed_version,
            "help_uri": f.help_uri,
        }

    events: list[dict[str, Any]] = []
    if new:
        rows = []
        for f in new:
            fid = uuid.uuid4()
            rows.append(
                {
                    "id": fid,
                    "o": org_id,
                    "a": asset_id,
                    "fp": f.fingerprint,
                    "tool": run.tool,
                    "s": scan_id,
                    **values(f),
                }
            )
            events.append(
                {
                    "o": org_id,
                    "f": fid,
                    "k": "detected",
                    "fr": None,
                    "to": "open",
                    "actor": actor,
                    "s": scan_id,
                }
            )
        db.execute(
            text(
                "INSERT INTO finding (id, org_id, asset_id, fingerprint, tool, category, rule_id, "
                "title, message, severity, path, start_line, end_line, cwe, cve, package, "
                "installed_version, fixed_version, help_uri, first_scan_id, last_scan_id) "
                "VALUES (:id, :o, :a, :fp, :tool, :category, :rule_id, :title, :message, "
                ":severity, :path, :start_line, :end_line, :cwe, :cve, :package, "
                ":installed_version, :fixed_version, :help_uri, :s, :s)"
            ),
            rows,
        )
    if seen:
        db.execute(
            text(
                "UPDATE finding SET last_seen_at = now(), last_scan_id = :s, title = :title, "
                "message = :message, severity = :severity, path = :path, "
                "start_line = :start_line, end_line = :end_line, cwe = :cwe, cve = :cve, "
                "package = :package, installed_version = :installed_version, "
                "fixed_version = :fixed_version, help_uri = :help_uri, "
                "status = CASE WHEN status = 'fixed' THEN 'open' ELSE status END, "
                "fixed_at = NULL, "
                "version = version + CASE WHEN status = 'fixed' THEN 1 ELSE 0 END WHERE id = :id"
            ),
            [{"id": row.id, "s": scan_id, **values(f)} for row, f in seen],
        )
        events += [
            {
                "o": org_id,
                "f": row.id,
                "k": "reopened",
                "fr": "fixed",
                "to": "open",
                "actor": actor,
                "s": scan_id,
            }
            for row, _ in reopened
        ]
    if gone:
        db.execute(
            text(
                "UPDATE finding SET status = 'fixed', fixed_at = now(), last_scan_id = :s, "
                "version = version + 1 WHERE id = :id"
            ),
            [{"id": row.id, "s": scan_id} for row in gone],
        )
        events += [
            {
                "o": org_id,
                "f": row.id,
                "k": "fixed",
                "fr": row.status,
                "to": "fixed",
                "actor": actor,
                "s": scan_id,
            }
            for row in gone
        ]
    if events:
        db.execute(
            text(
                "INSERT INTO finding_event (org_id, finding_id, kind, from_status, to_status, "
                "actor, scan_id) VALUES (:o, :f, :k, :fr, :to, :actor, :s)"
            ),
            events,
        )
    db.execute(
        text("UPDATE code_repository SET last_scan_at = now() WHERE id = :r"), {"r": repo_id}
    )
    db.execute(
        text("UPDATE asset SET coverage = 'monitored' WHERE id = :a AND coverage <> 'monitored'"),
        {"a": asset_id},
    )
    return scan_id


def _scan_rows(db: Session, where: str, params: dict[str, Any], limit: int = 50) -> list[ScanOut]:
    rows = db.execute(
        text(
            "SELECT sc.id, sc.code_repository_id, a.name AS asset_name, sc.tool, sc.tool_version, "
            "sc.categories, sc.source, sc.commit_sha, sc.ref, sc.results_total, sc.new_count, "
            "sc.reopened_count, sc.fixed_count, sc.received_at FROM scan sc "
            "JOIN asset a ON a.id = sc.asset_id WHERE sc.org_id = :o"
            + where
            + " ORDER BY sc.received_at DESC, sc.id LIMIT :lim"
        ),
        {**params, "lim": limit},
    ).all()
    return [ScanOut(**r._mapping) for r in rows]


def _record_scans(
    db: Session,
    org_id: uuid.UUID,
    repo: Any,
    runs: list[sarif.Run],
    *,
    source: Literal["ci", "upload"],
    actor: str,
    commit: str | None,
    ref: str | None,
) -> list[ScanOut]:
    ids = [
        ingest_run(
            db,
            org_id,
            repo.id,
            repo.asset_id,
            run,
            source=source,
            actor=actor,
            commit=commit,
            ref=ref,
        )
        for run in runs
    ]
    db.execute(text("SELECT acp_refresh_code_usage(:o)"), {"o": org_id})
    scans = _scan_rows(db, " AND sc.id = ANY(:ids)", {"o": org_id, "ids": ids})
    audit.record(
        db,
        org_id,
        actor,
        "code.scan_ingest",
        str(repo.id),
        {
            "source": source,
            "commit": commit,
            "scans": [
                {
                    "tool": s.tool,
                    "results": s.results_total,
                    "new": s.new_count,
                    "fixed": s.fixed_count,
                    "reopened": s.reopened_count,
                }
                for s in scans
            ],
        },
    )
    return scans


# --- repositories -----------------------------------------------------------------------------


@router.get("/code/summary", response_model=CodeSummary)
def summary(ctx: Annotated[OrgContext, Depends(require(Perm.FINDING_READ))]) -> CodeSummary:
    p = _scope(ctx)
    open_rows = ctx.db.execute(
        text(
            "SELECT f.severity, f.category, count(*) AS n FROM finding f "
            "JOIN asset a ON a.id = f.asset_id WHERE f.org_id = :o AND f.status = 'open'"
            + ASSET_SCOPE
            + " GROUP BY f.severity, f.category"
        ),
        p,
    ).all()
    sev: dict[str, int] = {}
    cat: dict[str, int] = dict.fromkeys(sarif.CATEGORIES, 0)
    for r in open_rows:
        sev[r.severity] = sev.get(r.severity, 0) + r.n
        cat[r.category] += r.n
    last = ctx.db.execute(
        text(
            "SELECT max(r.last_scan_at) FROM code_repository r JOIN asset a ON a.id = r.asset_id "
            "WHERE r.org_id = :o AND r.disabled_at IS NULL" + ASSET_SCOPE
        ),
        p,
    ).scalar_one()
    return CodeSummary(
        max_repositories=_limit(ctx.db, ctx.org_id),
        repositories_active=_active_count(ctx.db, ctx.org_id),
        open=SeverityCounts(**sev),
        open_by_category=cat,
        last_scan_at=last,
    )


@router.get("/code/repositories", response_model=list[RepositoryOut])
def list_repositories(
    ctx: Annotated[OrgContext, Depends(require(Perm.FINDING_READ))],
) -> list[RepositoryOut]:
    rows = ctx.db.execute(text(REPO_SELECT + " ORDER BY lower(a.name)"), _scope(ctx)).all()
    return [_repo_out(r) for r in rows]


@router.post("/code/repositories", response_model=RepositoryWithToken, status_code=201)
def enable_repository(
    body: RepositoryCreate, ctx: Annotated[OrgContext, Depends(require(Perm.CODE_MANAGE))]
) -> RepositoryWithToken:
    asset = _get_asset(ctx, body.asset_id)
    if asset.kind != "repository":
        raise problem(422, "asset_not_repository")
    if asset.status != "active":
        raise problem(409, "asset_retired")
    ctx.db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended('acp.code_repository:' || :o, 0))"),
        {"o": str(ctx.org_id)},
    )
    already = ctx.db.execute(
        text("SELECT 1 FROM code_repository WHERE asset_id = :a AND disabled_at IS NULL"),
        {"a": body.asset_id},
    ).first()
    if already:
        raise problem(409, "already_enabled")
    if _active_count(ctx.db, ctx.org_id) >= _limit(ctx.db, ctx.org_id):
        raise problem(409, "repo_limit_reached")
    try:
        rid = ctx.db.execute(
            text(
                "INSERT INTO code_repository (org_id, asset_id, default_branch, enabled_by) "
                "VALUES (:o, :a, :b, :u) RETURNING id"
            ),
            {"o": ctx.org_id, "a": body.asset_id, "b": body.default_branch, "u": ctx.user_id},
        ).scalar_one()
    except DBAPIError as e:  # backstop: the trigger enforces the same limit
        if "repo_limit_reached" in str(getattr(e.orig, "diag", None) and e.orig.diag.message_hint):  # type: ignore[union-attr]
            raise problem(409, "repo_limit_reached") from None
        raise
    raw = _issue_token(ctx.db, ctx.org_id, rid, ctx.user_id)
    audit.record(
        ctx.db,
        ctx.org_id,
        ctx.user_id,
        "code.repository_enable",
        str(rid),
        {"asset_id": str(body.asset_id), "default_branch": body.default_branch},
    )
    return RepositoryWithToken(**_get_repo(ctx, rid).model_dump(), ingest_token=raw)


@router.patch("/code/repositories/{repo_id}", response_model=RepositoryOut)
def update_repository(
    repo_id: uuid.UUID,
    body: RepositoryUpdate,
    ctx: Annotated[OrgContext, Depends(require(Perm.CODE_MANAGE))],
) -> RepositoryOut:
    current = _get_repo(ctx, repo_id, lock=True)
    if current.version != body.version:
        raise problem(409, "version_conflict")
    if body.default_branch != current.default_branch:
        ctx.db.execute(
            text(
                "UPDATE code_repository SET default_branch = :b, version = version + 1 "
                "WHERE id = :r"
            ),
            {"b": body.default_branch, "r": repo_id},
        )
        audit.record(
            ctx.db,
            ctx.org_id,
            ctx.user_id,
            "code.repository_update",
            str(repo_id),
            {"default_branch": body.default_branch},
        )
    return _get_repo(ctx, repo_id)


@router.post("/code/repositories/{repo_id}/token", response_model=RepositoryWithToken)
def rotate_token(
    repo_id: uuid.UUID, ctx: Annotated[OrgContext, Depends(require(Perm.CODE_MANAGE))]
) -> RepositoryWithToken:
    _get_repo(ctx, repo_id, lock=True)
    raw = _issue_token(ctx.db, ctx.org_id, repo_id, ctx.user_id)
    audit.record(ctx.db, ctx.org_id, ctx.user_id, "code.token_rotate", str(repo_id), {})
    return RepositoryWithToken(**_get_repo(ctx, repo_id).model_dump(), ingest_token=raw)


@router.post("/code/repositories/{repo_id}/disable", status_code=204)
def disable_repository(
    repo_id: uuid.UUID,
    body: Reason,
    ctx: Annotated[OrgContext, Depends(require(Perm.CODE_MANAGE))],
) -> None:
    """Stops analysis and revokes the token. Findings and scans are kept as history."""
    current = _get_repo(ctx, repo_id, lock=True)
    if current.version != body.version:
        raise problem(409, "version_conflict")
    disable_for_asset(ctx, current.asset_id, body.reason)
    ctx.db.execute(
        text("UPDATE asset SET coverage = 'not_monitored' WHERE id = :a"), {"a": current.asset_id}
    )


@router.post("/code/repositories/{repo_id}/scans", response_model=IngestResult, status_code=201)
def upload_scan(
    repo_id: uuid.UUID,
    # Authorization first: the body is read only for an allowed caller.
    ctx: Annotated[OrgContext, Depends(require(Perm.CODE_MANAGE))],
    report: Annotated[Any, Depends(read_report)],
    commit: Annotated[str | None, Query(max_length=64)] = None,
) -> IngestResult:
    """Manual SARIF upload from the browser (no CI needed for a first look)."""
    repo = _get_repo(ctx, repo_id, lock=True)
    runs = _parse(report)
    scans = _record_scans(
        ctx.db,
        ctx.org_id,
        repo,
        runs,
        source="upload",
        actor=str(ctx.user_id),
        commit=_commit(commit),
        ref=None,
    )
    return IngestResult(scans=scans)


@router.get("/code/scans", response_model=list[ScanOut])
def list_scans(
    ctx: Annotated[OrgContext, Depends(require(Perm.FINDING_READ))],
    repository_id: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[ScanOut]:
    where = ASSET_SCOPE
    params: dict[str, Any] = _scope(ctx)
    if repository_id:
        where += " AND sc.code_repository_id = :rid"
        params["rid"] = repository_id
    return _scan_rows(ctx.db, where, params, limit)


# --- findings ---------------------------------------------------------------------------------

FINDING_SELECT = (
    "SELECT f.id, f.asset_id, a.name AS asset_name, f.tool, f.category, f.rule_id, f.title, "
    "f.severity, f.path, f.start_line, f.status, f.first_seen_at, f.last_seen_at, f.version, "
    f"{sla.DUE_SQL} AS due_at "
)


@router.get("/findings", response_model=FindingPage)
def list_findings(
    ctx: Annotated[OrgContext, Depends(require(Perm.FINDING_READ))],
    status: Literal["open", "fixed", "accepted_risk", "false_positive", "triaged", "all"] = "open",
    severity: Annotated[list[sarif.Severity] | None, Query()] = None,
    category: sarif.Category | None = None,
    asset_id: uuid.UUID | None = None,
    system_id: uuid.UUID | None = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    overdue: bool = False,
    sort: Literal["severity", "due"] = "severity",
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> FindingPage:
    """`overdue` keeps open findings past their deadline; `sort=due` puts the nearest first."""
    where = ""
    days, _, _ = sla.days_for(ctx.db, ctx.org_id)
    params: dict[str, Any] = {**_scope(ctx), **sla.params(days)}
    if overdue:
        where += f" AND ({sla.DUE_SQL}) < now()"
    if status == "triaged":
        where += " AND f.status IN ('accepted_risk', 'false_positive')"
    elif status != "all":
        where += " AND f.status = :st"
        params["st"] = status
    if severity:
        where += " AND f.severity = ANY(:sev)"
        params["sev"] = list(severity)
    if category:
        where += " AND f.category = :cat"
        params["cat"] = category
    if asset_id:
        where += " AND f.asset_id = :aid"
        params["aid"] = asset_id
    if system_id:
        where += (
            " AND EXISTS (SELECT 1 FROM system_asset l WHERE l.asset_id = f.asset_id "
            "AND l.system_id = :sid AND l.unlinked_at IS NULL)"
        )
        params["sid"] = system_id
    if q:
        where += (
            " AND (f.title ILIKE :q OR f.rule_id ILIKE :q OR f.path ILIKE :q OR f.package ILIKE :q)"
        )
        params["q"] = "%" + q.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_") + "%"
    base = (
        " FROM finding f JOIN asset a ON a.id = f.asset_id WHERE f.org_id = :o"
        + ASSET_SCOPE
        + where
    )
    total = ctx.db.execute(text("SELECT count(*)" + base), params).scalar_one()
    order = SEVERITY_RANK if sort == "severity" else f"({sla.DUE_SQL}) NULLS LAST, {SEVERITY_RANK}"
    rows = ctx.db.execute(
        text(
            FINDING_SELECT + base + f" ORDER BY {order}, f.last_seen_at DESC, f.id "
            "LIMIT :lim OFFSET :off"
        ),
        {**params, "lim": limit, "off": offset},
    ).all()
    return FindingPage(total=total, items=[FindingOut(**r._mapping) for r in rows])


@router.get("/findings/{finding_id}", response_model=FindingDetail)
def get_finding(
    finding_id: uuid.UUID, ctx: Annotated[OrgContext, Depends(require(Perm.FINDING_READ))]
) -> FindingDetail:
    row = ctx.db.execute(
        text(
            FINDING_SELECT + ", f.message, f.end_line, f.cwe, f.cve, f.package, "
            "f.installed_version, f.fixed_version, f.help_uri, f.fixed_at, f.triage_reason, "
            "(SELECT u.email FROM app_user u WHERE u.id = f.triaged_by) AS triaged_by_email, "
            "f.triaged_at, (SELECT r.default_branch FROM code_repository r "
            " WHERE r.asset_id = f.asset_id AND r.disabled_at IS NULL) AS default_branch, "
            "COALESCE((SELECT json_agg(json_build_object('id', s.id, 'name', s.name) "
            "  ORDER BY lower(s.name)) FROM system_asset l JOIN system s ON s.id = l.system_id "
            "  WHERE l.asset_id = f.asset_id AND l.unlinked_at IS NULL AND (NOT :limited OR "
            "  EXISTS (SELECT 1 FROM system_assignment sa WHERE sa.system_id = s.id "
            "  AND sa.user_id = :me))), '[]') AS systems "
            "FROM finding f JOIN asset a ON a.id = f.asset_id "
            "WHERE f.org_id = :o AND f.id = :fid" + ASSET_SCOPE
        ),
        {**_scope(ctx), **sla.params(sla.days_for(ctx.db, ctx.org_id)[0]), "fid": finding_id},
    ).one_or_none()
    if row is None:
        raise problem(404, "not_found")
    events = ctx.db.execute(
        text(
            "SELECT e.kind, e.from_status, e.to_status, e.reason, e.actor, e.scan_id, "
            "e.occurred_at, (SELECT u.email FROM app_user u WHERE u.id::text = e.actor) "
            "AS actor_email FROM finding_event e WHERE e.finding_id = :f ORDER BY e.id"
        ),
        {"f": finding_id},
    ).all()
    return FindingDetail(**row._mapping, events=[FindingEvent(**e._mapping) for e in events])


@router.post("/findings/{finding_id}/triage", response_model=FindingDetail)
def triage(
    finding_id: uuid.UUID,
    body: Triage,
    ctx: Annotated[OrgContext, Depends(require(Perm.FINDING_TRIAGE))],
) -> FindingDetail:
    current = get_finding(finding_id, ctx)
    if current.version != body.version:
        raise problem(409, "version_conflict")
    if current.status == "fixed":
        raise problem(409, "finding_fixed")
    if current.status == body.status:
        raise problem(409, "status_unchanged")
    ctx.db.execute(
        text(
            "UPDATE finding SET status = :s, triage_reason = :r, triaged_by = :u, "
            "triaged_at = now(), version = version + 1 WHERE id = :f AND version = :v"
        ),
        {"s": body.status, "r": body.reason, "u": ctx.user_id, "f": finding_id, "v": body.version},
    )
    ctx.db.execute(
        text(
            "INSERT INTO finding_event (org_id, finding_id, kind, from_status, to_status, reason, "
            "actor) VALUES (:o, :f, 'triaged', :fr, :to, :r, :a)"
        ),
        {
            "o": ctx.org_id,
            "f": finding_id,
            "fr": current.status,
            "to": body.status,
            "r": body.reason,
            "a": str(ctx.user_id),
        },
    )
    ctx.db.execute(text("SELECT acp_refresh_code_usage(:o)"), {"o": ctx.org_id})
    audit.record(
        ctx.db,
        ctx.org_id,
        ctx.user_id,
        "finding.triage",
        str(finding_id),
        {
            "from": current.status,
            "to": body.status,
            "reason": body.reason,
            "rule_id": current.rule_id,
        },
    )
    return get_finding(finding_id, ctx)


# --- ingestion from CI ------------------------------------------------------------------------


def _ingest_session(
    engine: Annotated[Engine, Depends(engine_dep)],
    authorization: Annotated[str | None, Header()] = None,
) -> Iterator[tuple[Session, Any]]:
    """Authenticate the CI token and open a transaction bound to its organization."""
    scheme, _, raw = (authorization or "").partition(" ")
    raw = raw.strip()
    if scheme.lower() != "bearer" or not raw.startswith(TOKEN_PREFIX) or len(raw) > 128:
        raise problem(401, "invalid_token")
    with scoped_session(engine, ingest_hash=digest(raw)) as s:
        token = s.execute(
            text(
                "SELECT id, org_id, code_repository_id FROM ingest_token "
                "WHERE token_hash = :h AND revoked_at IS NULL"
            ),
            {"h": digest(raw)},
        ).one_or_none()
        if token is None:
            raise problem(401, "invalid_token")
        bind(s, ingest_hash=None, org_id=token.org_id)
        repo = s.execute(
            text(
                "SELECT r.id, r.asset_id, r.default_branch FROM code_repository r "
                "JOIN asset a ON a.id = r.asset_id WHERE r.id = :r AND r.disabled_at IS NULL "
                "AND a.status = 'active' FOR UPDATE OF r"
            ),
            {"r": token.code_repository_id},
        ).one_or_none()
        if repo is None:
            raise problem(401, "invalid_token")
        s.execute(
            text("UPDATE ingest_token SET last_used_at = now() WHERE id = :t"), {"t": token.id}
        )
        yield s, (token, repo)


@ingest_router.post("/sarif", response_model=IngestResult, status_code=201)
def ingest_sarif(
    auth: Annotated[tuple[Session, Any], Depends(_ingest_session, scope="function")],
    report: Annotated[Any, Depends(read_report)],
    commit: Annotated[str | None, Query(max_length=64)] = None,
    ref: Annotated[str | None, Query(max_length=250)] = None,
) -> IngestResult:
    """Receive SARIF from the customer's CI. Authorization: Bearer acp_ing_..."""
    db, (token, repo) = auth
    branch = _ref(ref, repo.default_branch)
    runs = _parse(report)
    scans = _record_scans(
        db,
        token.org_id,
        repo,
        runs,
        source="ci",
        actor=f"ingest_token:{token.id}",
        commit=_commit(commit),
        ref=branch,
    )
    return IngestResult(scans=scans)
