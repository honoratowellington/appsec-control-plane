"""Organization data export (LGPD, closing a customer: FECHAMENTO-v0.3 risk 6).

The Administrator downloads everything the organization holds in one JSON file: before the
contract ends, for their own records, or to answer a data subject request. The export runs in
the organization's own transaction context (RLS), so it can never include another customer.

Never exported: token, invitation and session hashes, CSRF hashes, OIDC login state, the
Owner's contract notes and platform audit. Those are credentials or the platform's own data.
"""

import json
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy import text

from acp import __version__, audit
from acp.deps import OrgContext, require
from acp.rbac import Perm

router = APIRouter(prefix="/v1/orgs/{org_id}", tags=["export"])

FORMAT = "acp-org-export"
FORMAT_VERSION = 1


def _all(table: str, order: str) -> str:
    return f"SELECT to_jsonb(t) AS j FROM {table} t WHERE t.org_id = :o ORDER BY {order}"  # noqa: S608


# name -> query returning one json column "j". Explicit columns where a table holds a
# credential hash; `to_jsonb(t)` elsewhere so new columns are exported without code changes.
TABLES: dict[str, str] = {
    "members": (
        "SELECT json_build_object('user_id', m.user_id, 'email', u.email, "
        "'display_name', u.display_name, 'role', m.role, 'status', m.status, "
        "'created_at', m.created_at, 'updated_at', m.updated_at) AS j "
        "FROM membership m JOIN app_user u ON u.id = m.user_id WHERE m.org_id = :o "
        "ORDER BY m.created_at, m.user_id"
    ),
    "invitations": (
        "SELECT to_jsonb(t) - 'token_hash' AS j FROM invitation t WHERE t.org_id = :o "
        "ORDER BY t.created_at, t.id"
    ),
    "consultant_grants": (
        "SELECT to_jsonb(t) || jsonb_build_object('email', "
        "(SELECT u.email FROM app_user u WHERE u.id = t.user_id)) AS j "
        "FROM consultant_grant t WHERE t.org_id = :o ORDER BY t.created_at, t.id"
    ),
    "systems": _all("system", "t.created_at, t.id"),
    "system_owner_events": (
        "SELECT to_jsonb(t) AS j FROM system_owner_event t WHERE t.org_id = :o ORDER BY t.id"
    ),
    "system_assignments": (
        "SELECT to_jsonb(t) AS j FROM system_assignment t WHERE t.org_id = :o "
        "ORDER BY t.system_id, t.user_id"
    ),
    "assets": _all("asset", "t.created_at, t.id"),
    "system_assets": (
        "SELECT to_jsonb(t) AS j FROM system_asset t WHERE t.org_id = :o ORDER BY t.id"
    ),
    "policies": _all("policy", "t.created_at, t.id"),
    "policy_versions": (
        "SELECT to_jsonb(t) AS j FROM policy_version t WHERE t.org_id = :o ORDER BY t.id"
    ),
    "code_repositories": (
        "SELECT to_jsonb(t) AS j FROM code_repository t WHERE t.org_id = :o "
        "ORDER BY t.enabled_at, t.id"
    ),
    "ingest_tokens": (
        "SELECT to_jsonb(t) - 'token_hash' AS j FROM ingest_token t WHERE t.org_id = :o "
        "ORDER BY t.created_at, t.id"
    ),
    "scans": "SELECT to_jsonb(t) AS j FROM scan t WHERE t.org_id = :o ORDER BY t.received_at, t.id",
    "findings": (
        "SELECT to_jsonb(t) AS j FROM finding t WHERE t.org_id = :o ORDER BY t.first_seen_at, t.id"
    ),
    "finding_events": (
        "SELECT to_jsonb(t) AS j FROM finding_event t WHERE t.org_id = :o ORDER BY t.id"
    ),
    "gate_checks": (
        "SELECT to_jsonb(t) AS j FROM gate_check t WHERE t.org_id = :o ORDER BY t.received_at, t.id"
    ),
    "finding_sla": "SELECT to_jsonb(t) AS j FROM finding_sla t WHERE t.org_id = :o",
    "sso": "SELECT to_jsonb(t) AS j FROM org_sso t WHERE t.org_id = :o",
    "audit_events": "SELECT to_jsonb(t) AS j FROM audit_event t WHERE t.org_id = :o ORDER BY t.id",
}


@router.get("/export")
def export_organization(ctx: Annotated[OrgContext, Depends(require(Perm.ORG_EXPORT))]) -> Response:
    """Download the organization's data as JSON. Audited before the data is read."""
    audit.record(ctx.db, ctx.org_id, ctx.user_id, "org.export", str(ctx.org_id))
    org = ctx.db.execute(
        text("SELECT to_jsonb(o) AS j FROM organization o WHERE o.id = :o"), {"o": ctx.org_id}
    ).scalar_one()
    data: dict[str, Any] = {
        "format": FORMAT,
        "format_version": FORMAT_VERSION,
        "api_version": __version__,
        "exported_at": datetime.now(UTC).isoformat(),
        "exported_by": str(ctx.user_id),
        "organization": org,
        "excluded": [
            "credential hashes (sessions, invitations, ingest tokens)",
            "platform owner contract and notes",
        ],
        "tables": {},
    }
    for name, sql in TABLES.items():
        data["tables"][name] = list(ctx.db.execute(text(sql), {"o": ctx.org_id}).scalars())
    stamp = datetime.now(UTC).strftime("%Y%m%d")
    return Response(
        content=json.dumps(data, default=str, ensure_ascii=False, indent=1),
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="organizacao-{ctx.org_id}-{stamp}.json"',
            "Cache-Control": "no-store",
        },
    )
