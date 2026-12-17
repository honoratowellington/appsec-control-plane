"""Code analysis (ADR-0021): repository limit, CI ingestion, reconciliation, triage, scope."""

import copy
import json
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from test_identity import User, app, idp, join, org, user  # noqa: F401
from test_inventory import link, mk_asset, mk_system
from test_platform import grant_role, owner  # noqa: F401

from acp.db import scoped_session

pytestmark = pytest.mark.db
FIXTURES = Path(__file__).parent / "fixtures" / "sarif"


def report(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / f"{name}.sarif").read_text())  # type: ignore[no-any-return]


def repo_asset(u: User, org_id: str, name: str = "loja-web") -> dict[str, Any]:
    return mk_asset(u, org_id, kind="repository", name=name, external_id=f"github:acme/{name}")


def enable(u: User, org_id: str, asset_id: str, **kw: Any) -> httpx2.Response:
    return u.post(f"/v1/orgs/{org_id}/code/repositories", {"asset_id": asset_id, **kw})


def ingest(app: FastAPI, token: str, body: Any, **params: str) -> httpx2.Response:
    """The customer's CI: no cookies, no Origin, only the bearer token."""
    c = TestClient(app, base_url="http://127.0.0.1")
    return c.post(
        "/v1/ingest/sarif",
        content=json.dumps(body),
        params=params,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/sarif+json"},
    )


def findings(u: User, org_id: str, **params: Any) -> dict[str, Any]:
    r = u.get(f"/v1/orgs/{org_id}/findings", params=params)
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


@pytest.fixture()
def enabled(org: tuple[User, str]) -> tuple[User, str, dict[str, Any]]:
    admin, org_id = org
    asset = repo_asset(admin, org_id)
    r = enable(admin, org_id, asset["id"])
    assert r.status_code == 201, r.text
    return admin, org_id, r.json()


# --- repositories and the limit --------------------------------------------------------------


def test_poc_allows_one_repository(org: tuple[User, str]) -> None:
    admin, org_id = org
    a, b = repo_asset(admin, org_id, "a"), repo_asset(admin, org_id, "b")
    first = enable(admin, org_id, a["id"])
    assert first.status_code == 201
    body = first.json()
    assert (
        body["ingest_token"].startswith("acp_ing_")
        and body["token"]["prefix"] == body["ingest_token"][:12]
    )
    r = enable(admin, org_id, b["id"])
    assert r.status_code == 409 and r.json()["detail"]["code"] == "repo_limit_reached"
    assert enable(admin, org_id, a["id"]).json()["detail"]["code"] == "already_enabled"
    s = admin.get(f"/v1/orgs/{org_id}/code/summary").json()
    assert (s["max_repositories"], s["repositories_active"]) == (1, 1)
    assert s["merge_authorization"] == "disabled"
    # The token is shown once: listing shows only its prefix.
    listed = admin.get(f"/v1/orgs/{org_id}/code/repositories").json()
    assert "ingest_token" not in listed[0]


def test_limit_is_enforced_by_the_database(
    pg: dict[str, Engine], enabled: tuple[User, str, dict[str, Any]]
) -> None:
    admin, org_id, _ = enabled
    other = repo_asset(admin, org_id, "other")
    with pytest.raises(Exception, match="limit reached"):
        with scoped_session(pg["app"], org_id=uuid.UUID(org_id)) as s:
            s.execute(
                text(
                    "INSERT INTO code_repository (org_id, asset_id, enabled_by) VALUES (:o, :a, :u)"
                ),
                {"o": org_id, "a": other["id"], "u": admin.id},
            )


def test_only_repositories_and_only_managers(
    org: tuple[User, str], user: Callable[..., User]
) -> None:
    admin, org_id = org
    api = mk_asset(admin, org_id, kind="api", name="API")
    assert enable(admin, org_id, api["id"]).json()["detail"]["code"] == "asset_not_repository"
    dev, auditor = user(), user()
    join(admin, org_id, dev, "developer")
    join(admin, org_id, auditor, "auditor")
    repo = repo_asset(admin, org_id)
    assert enable(dev, org_id, repo["id"]).status_code == 403
    assert enable(auditor, org_id, repo["id"]).status_code == 403
    assert auditor.get(f"/v1/orgs/{org_id}/findings").status_code == 200


def test_owner_raises_the_limit(org: tuple[User, str], owner: User) -> None:  # noqa: F811
    admin, org_id = org
    a, b = repo_asset(admin, org_id, "a"), repo_asset(admin, org_id, "b")
    enable(admin, org_id, a["id"])
    c = owner.get(f"/v1/platform/customers/{org_id}").json()
    assert (c["max_code_repositories"], c["code_repositories_active"]) == (1, 1)
    r = owner.c.put(
        f"/v1/platform/customers/{org_id}/entitlements",
        json={"base_version": 0, "max_code_repositories": 2},
        headers=owner.headers(),
    )
    assert r.status_code == 200, r.text
    assert r.json()["max_code_repositories"] == 2 and r.json()["entitlement_version"] == 1
    assert enable(admin, org_id, b["id"]).status_code == 201
    stale = owner.c.put(
        f"/v1/platform/customers/{org_id}/entitlements",
        json={"base_version": 0, "max_code_repositories": 5},
        headers=owner.headers(),
    )
    assert stale.status_code == 409
    actions = [e["action"] for e in owner.get("/v1/platform/audit").json()]
    assert "entitlement.update" in actions
    # Customers cannot raise their own limit, even straight in the database context.
    engine = owner.c.app.state.engine  # type: ignore[attr-defined]
    with scoped_session(engine, org_id=uuid.UUID(org_id)) as s:
        assert s.execute(text("SELECT max_code_repositories FROM org_entitlement")).scalar() == 2
        done = s.execute(
            text("UPDATE org_entitlement SET max_code_repositories = 50 RETURNING org_id")
        ).all()
        assert done == []
    with pytest.raises(Exception, match="row-level security"):
        with scoped_session(engine, org_id=uuid.UUID(org_id)) as s:
            s.execute(
                text(
                    "INSERT INTO org_entitlement (org_id, max_code_repositories, updated_by) "
                    "VALUES (:o, 50, :u)"
                ),
                {"o": org_id, "u": admin.id},
            )


# --- ingestion --------------------------------------------------------------------------------


def test_ci_ingest_creates_findings_and_audit(
    app: FastAPI, enabled: tuple[User, str, dict[str, Any]], pg: dict[str, Engine]
) -> None:
    admin, org_id, repo = enabled
    token = repo["ingest_token"]
    r = ingest(app, token, report("semgrep"), commit="a" * 40, ref="refs/heads/main")
    assert r.status_code == 201, r.text
    [scan] = r.json()["scans"]
    assert (scan["tool"], scan["results_total"], scan["new_count"], scan["source"]) == (
        "semgrep",
        2,
        2,
        "ci",
    )
    assert r.json()["merge_authorization"] == "disabled"
    for name in ("gitleaks", "trivy"):
        assert ingest(app, token, report(name)).status_code == 201
    page = findings(admin, org_id)
    assert page["total"] == 5
    assert [f["severity"] for f in page["items"]][:4] == ["high"] * 4  # sorted by severity
    s = admin.get(f"/v1/orgs/{org_id}/code/summary").json()
    assert s["open_by_category"] == {"sast": 2, "secrets": 1, "sca": 1, "iac": 1}
    assert s["last_scan_at"] is not None
    listed = admin.get(f"/v1/orgs/{org_id}/assets", params={"kind": "repository"}).json()
    assert listed[0]["coverage"] == "monitored"
    audit = admin.get(f"/v1/orgs/{org_id}/audit").json()
    ingest_events = [e for e in audit if e["action"] == "code.scan_ingest"]
    assert len(ingest_events) == 3 and ingest_events[0]["actor"].startswith("ingest_token:")
    # Secret values and code excerpts never reach the database.
    with scoped_session(pg["migrator"]) as db:
        dump = db.execute(
            text("SELECT string_agg(row_to_json(f)::text, '') FROM finding f")
        ).scalar_one()
    assert "FAKE-SECRET" not in dump and "objects.raw(request" not in dump


def test_ingest_rejects_bad_tokens_refs_and_reports(
    app: FastAPI, enabled: tuple[User, str, dict[str, Any]]
) -> None:
    admin, org_id, repo = enabled
    token = repo["ingest_token"]
    assert ingest(app, "acp_ing_forged", report("semgrep")).status_code == 401
    assert ingest(app, "", report("semgrep")).status_code == 401
    r = ingest(app, token, report("semgrep"), ref="feature/x")
    assert r.status_code == 422 and r.json()["detail"]["code"] == "ref_not_default_branch"
    r = ingest(app, token, report("semgrep"), commit="not-a-sha")
    assert r.json()["detail"]["code"] == "commit_invalid"
    r = ingest(app, token, {"version": "2.0.0", "runs": []})
    assert r.json()["detail"]["code"] == "sarif_version"
    c = TestClient(app, base_url="http://127.0.0.1")
    r = c.post(
        "/v1/ingest/sarif",
        content=b"{not json",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 422 and r.json()["detail"]["code"] == "sarif_invalid"
    r = c.post(
        "/v1/ingest/sarif",
        content=b"x",
        headers={"Authorization": f"Bearer {token}", "Content-Length": str(30 * 1024 * 1024)},
    )
    assert r.status_code == 413
    # Nothing was recorded by the rejected requests.
    assert admin.get(f"/v1/orgs/{org_id}/code/scans").json() == []


def test_rotation_and_disable_revoke_the_token(
    app: FastAPI, enabled: tuple[User, str, dict[str, Any]]
) -> None:
    admin, org_id, repo = enabled
    old = repo["ingest_token"]
    r = admin.post(f"/v1/orgs/{org_id}/code/repositories/{repo['id']}/token")
    assert r.status_code == 200
    new = r.json()["ingest_token"]
    assert new != old
    assert ingest(app, old, report("gitleaks")).status_code == 401
    assert ingest(app, new, report("gitleaks")).status_code == 201
    r = admin.post(
        f"/v1/orgs/{org_id}/code/repositories/{repo['id']}/disable",
        {"version": repo["version"], "reason": "Fim da avaliação deste repositório"},
    )
    assert r.status_code == 204, r.text
    assert ingest(app, new, report("gitleaks")).status_code == 401
    s = admin.get(f"/v1/orgs/{org_id}/code/summary").json()
    assert s["repositories_active"] == 0
    # History is kept and the slot is free again.
    assert findings(admin, org_id)["total"] == 1
    other = repo_asset(admin, org_id, "outro")
    assert enable(admin, org_id, other["id"]).status_code == 201


def test_retiring_the_asset_stops_analysis(
    app: FastAPI, enabled: tuple[User, str, dict[str, Any]]
) -> None:
    admin, org_id, repo = enabled
    r = admin.post(
        f"/v1/orgs/{org_id}/assets/{repo['asset_id']}/retire",
        {"version": 1, "reason": "Repositório arquivado no GitHub"},
    )
    assert r.status_code == 200, r.text
    assert ingest(app, repo["ingest_token"], report("gitleaks")).status_code == 401
    assert admin.get(f"/v1/orgs/{org_id}/code/repositories").json() == []


def test_reconciliation_fixes_and_reopens(
    app: FastAPI, enabled: tuple[User, str, dict[str, Any]]
) -> None:
    admin, org_id, repo = enabled
    token = repo["ingest_token"]
    full = report("semgrep")
    ingest(app, token, full)
    partial = copy.deepcopy(full)
    partial["runs"][0]["results"] = partial["runs"][0]["results"][:1]
    [scan] = ingest(app, token, partial).json()["scans"]
    assert (scan["new_count"], scan["fixed_count"]) == (0, 1)
    # Other tools are not touched by a Semgrep scan.
    ingest(app, token, report("gitleaks"))
    ingest(app, token, partial)
    assert findings(admin, org_id)["total"] == 2
    fixed = findings(admin, org_id, status="fixed")["items"]
    assert len(fixed) == 1 and fixed[0]["rule_id"].endswith("insecure-document-method")
    [scan] = ingest(app, token, full).json()["scans"]
    assert scan["reopened_count"] == 1
    detail = admin.get(f"/v1/orgs/{org_id}/findings/{fixed[0]['id']}").json()
    assert [e["kind"] for e in detail["events"]] == ["detected", "fixed", "reopened"]
    assert detail["status"] == "open" and detail["fixed_at"] is None


def test_manual_upload_from_the_browser(enabled: tuple[User, str, dict[str, Any]]) -> None:
    admin, org_id, repo = enabled
    r = admin.post(f"/v1/orgs/{org_id}/code/repositories/{repo['id']}/scans", report("trivy"))
    assert r.status_code == 201, r.text
    assert r.json()["scans"][0]["source"] == "upload"
    scans = admin.get(f"/v1/orgs/{org_id}/code/scans").json()
    assert scans[0]["tool"] == "trivy" and scans[0]["categories"] == ["iac", "sca"]
    # The browser path needs the CSRF token like every other write.
    r = admin.c.post(
        f"/v1/orgs/{org_id}/code/repositories/{repo['id']}/scans",
        json=report("trivy"),
        headers={"Origin": "http://127.0.0.1:5173"},
    )
    assert r.status_code == 403


# --- triage, scope and isolation --------------------------------------------------------------


def test_triage_is_versioned_explained_and_audited(
    app: FastAPI, enabled: tuple[User, str, dict[str, Any]], user: Callable[..., User]
) -> None:
    admin, org_id, repo = enabled
    ingest(app, repo["ingest_token"], report("gitleaks"))
    [f] = findings(admin, org_id)["items"]
    url = f"/v1/orgs/{org_id}/findings/{f['id']}/triage"
    auditor = user()
    join(admin, org_id, auditor, "auditor")
    body = {"version": 1, "status": "false_positive", "reason": "Chave de teste sem acesso real"}
    assert auditor.post(url, body).status_code == 403
    assert admin.post(url, {**body, "reason": "curto"}).status_code == 422
    r = admin.post(url, body)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "false_positive" and r.json()["triaged_by_email"] == admin.email
    assert admin.post(url, body).json()["detail"]["code"] == "version_conflict"
    assert findings(admin, org_id)["total"] == 0
    assert findings(admin, org_id, status="triaged")["total"] == 1
    # Still reported by the scanner: the triage is kept.
    ingest(app, repo["ingest_token"], report("gitleaks"))
    detail = admin.get(f"/v1/orgs/{org_id}/findings/{f['id']}").json()
    assert detail["status"] == "false_positive"
    assert detail["events"][-1]["actor_email"] == admin.email
    audit = admin.get(f"/v1/orgs/{org_id}/audit").json()
    assert any(e["action"] == "finding.triage" for e in audit)


def test_developer_sees_only_assigned_systems(
    app: FastAPI, enabled: tuple[User, str, dict[str, Any]], user: Callable[..., User]
) -> None:
    admin, org_id, repo = enabled
    ingest(app, repo["ingest_token"], report("gitleaks"))
    dev = user()
    join(admin, org_id, dev, "developer")
    assert findings(dev, org_id)["total"] == 0
    [f] = findings(admin, org_id)["items"]
    assert dev.get(f"/v1/orgs/{org_id}/findings/{f['id']}").status_code == 404
    assert dev.get(f"/v1/orgs/{org_id}/code/repositories").json() == []
    system = mk_system(admin, org_id, "Loja")
    assert link(admin, org_id, system["id"], repo["asset_id"]) == 204
    admin.c.put(
        f"/v1/orgs/{org_id}/systems/{system['id']}/assignments/{dev.id}", headers=admin.headers()
    )
    assert findings(dev, org_id)["total"] == 1
    assert findings(admin, org_id, system_id=system["id"])["total"] == 1
    assert (
        dev.post(
            f"/v1/orgs/{org_id}/findings/{f['id']}/triage",
            {"version": 1, "status": "accepted_risk", "reason": "Risco aceito pelo time"},
        ).status_code
        == 403
    )


def test_other_organizations_see_nothing(
    app: FastAPI,
    enabled: tuple[User, str, dict[str, Any]],
    user: Callable[..., User],
    pg: dict[str, Engine],
) -> None:
    admin, org_id, repo = enabled
    ingest(app, repo["ingest_token"], report("gitleaks"))
    [f] = findings(admin, org_id)["items"]
    outsider = user()
    other = outsider.post("/v1/orgs", {"name": "Outra"}).json()["id"]
    assert outsider.get(f"/v1/orgs/{other}/findings/{f['id']}").status_code == 404
    assert findings(outsider, other)["total"] == 0
    assert outsider.get(f"/v1/orgs/{org_id}/findings").status_code == 404
    with scoped_session(pg["app"], org_id=uuid.UUID(other)) as s:
        for table in ("finding", "finding_event", "scan", "code_repository", "ingest_token"):
            assert s.execute(text(f"SELECT count(*) FROM {table}")).scalar_one() == 0, table  # noqa: S608
    with scoped_session(pg["app"]) as s:
        for table in ("finding", "scan", "ingest_token", "org_entitlement"):
            assert s.execute(text(f"SELECT count(*) FROM {table}")).scalar_one() == 0, table  # noqa: S608


def test_upload_body_is_not_read_before_authorization(
    app: FastAPI, enabled: tuple[User, str, dict[str, Any]], user: Callable[..., User]
) -> None:
    admin, org_id, repo = enabled
    auditor = user()
    join(admin, org_id, auditor, "auditor")
    r = auditor.c.post(
        f"/v1/orgs/{org_id}/code/repositories/{repo['id']}/scans",
        content=b"{not json",
        headers=auditor.headers(),
    )
    assert r.status_code == 403  # not 422: the body was never parsed
