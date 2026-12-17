"""Merge gate (ADR-0022): pull request checks against the effective policy, from the CI."""

import json
import uuid
from typing import Any

import httpx2
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from test_code import enabled, findings, ingest, report  # noqa: F401
from test_identity import User, app, idp, join, org, user  # noqa: F401
from test_inventory import link, mk_system
from test_policies import put

from acp.db import scoped_session

pytestmark = pytest.mark.db

SAST = {"module": "sast", "severities": ["CRITICAL", "HIGH"], "branches": ["main"]}


def gate(app: FastAPI, token: str, body: Any, **params: str) -> httpx2.Response:
    c = TestClient(app, base_url="http://127.0.0.1")
    return c.post(
        "/v1/ingest/gate",
        content=json.dumps(body),
        params=params,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/sarif+json"},
    )


def test_monitor_reports_and_never_blocks(
    app: FastAPI, enabled: tuple[User, str, dict[str, Any]]
) -> None:
    admin, org_id, repo = enabled
    put(admin, org_id, "org/org", 0, [SAST])
    r = gate(app, repo["ingest_token"], report("semgrep"), branch="main", commit="b" * 40)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["decision"] == "pass" and body["merge_authorization"] == "disabled"
    [run] = body["runs"]
    # Only the High SAST result is selected; the Medium one is outside the rule.
    assert (run["blocking_count"], run["monitor_count"], run["results_total"]) == (0, 1, 2)
    assert run["items"][0]["mode"] == "monitor" and "[monitor] HIGH" in body["summary"]
    # A pull request check never touches the default branch view.
    assert findings(admin, org_id)["total"] == 0


def test_enforce_blocks_new_findings_and_is_audited(
    app: FastAPI, enabled: tuple[User, str, dict[str, Any]]
) -> None:
    admin, org_id, repo = enabled
    put(admin, org_id, "org/org", 0, [{**SAST, "mode": "enforce"}])
    token = repo["ingest_token"]
    r = gate(app, token, report("semgrep"), branch="refs/heads/main")
    assert r.json()["decision"] == "block" and r.json()["branch"] == "main"
    assert "BLOQUEADO" in r.json()["summary"]
    # Another target branch is outside the rule.
    assert gate(app, token, report("semgrep"), branch="develop").json()["decision"] == "pass"
    # Another module (secrets) has no rule.
    assert gate(app, token, report("gitleaks"), branch="main").json()["decision"] == "pass"
    events = admin.get(f"/v1/orgs/{org_id}/audit", params={"action": "code.gate_block"}).json()
    assert len(events) == 1 and events[0]["actor"].startswith("ingest_token:")
    checks = admin.get(f"/v1/orgs/{org_id}/code/gate-checks").json()
    assert [c["decision"] for c in checks] == ["pass", "pass", "block"]
    blocked = admin.get(f"/v1/orgs/{org_id}/code/gate-checks", params={"decision": "block"})
    assert blocked.json()[0]["items"][0]["rule_id"].startswith("python.django")


def test_differential_baseline_ignores_known_debt_and_triage(
    app: FastAPI, enabled: tuple[User, str, dict[str, Any]]
) -> None:
    admin, org_id, repo = enabled
    token = repo["ingest_token"]
    assert ingest(app, token, report("semgrep"), ref="main").status_code == 201
    put(admin, org_id, "org/org", 0, [{**SAST, "mode": "enforce"}])
    # Already open on the default branch: not new, does not block.
    assert gate(app, token, report("semgrep"), branch="main").json()["decision"] == "pass"
    put(admin, org_id, "org/org", 1, [{**SAST, "mode": "enforce", "baseline": "all_findings"}])
    assert gate(app, token, report("semgrep"), branch="main").json()["decision"] == "block"
    high = findings(admin, org_id, severity="high")["items"][0]
    r = admin.post(
        f"/v1/orgs/{org_id}/findings/{high['id']}/triage",
        {"version": high["version"], "status": "accepted_risk", "reason": "Compensating WAF rule"},
    )
    assert r.status_code == 200, r.text
    assert gate(app, token, report("semgrep"), branch="main").json()["decision"] == "pass"


def test_strictest_linked_system_wins(
    app: FastAPI, enabled: tuple[User, str, dict[str, Any]]
) -> None:
    admin, org_id, repo = enabled
    loja, pay = mk_system(admin, org_id, "Loja"), mk_system(admin, org_id, "Pagamentos")
    link(admin, org_id, loja["id"], repo["asset_id"])
    link(admin, org_id, pay["id"], repo["asset_id"])
    put(admin, org_id, "org/org", 0, [SAST])
    put(admin, org_id, f"system/{pay['id']}", 0, [{**SAST, "mode": "enforce"}])
    r = gate(app, repo["ingest_token"], report("semgrep"), branch="main").json()
    assert r["decision"] == "block" and r["runs"][0]["items"][0]["system"] == "Pagamentos"


def test_gate_rejects_bad_input_and_needs_the_token(
    app: FastAPI, enabled: tuple[User, str, dict[str, Any]]
) -> None:
    _, _, repo = enabled
    token = repo["ingest_token"]
    assert gate(app, "acp_ing_nope", report("semgrep"), branch="main").status_code == 401
    assert gate(app, token, report("semgrep")).status_code == 422  # branch is required
    bad = gate(app, token, report("semgrep"), branch="../x")
    assert bad.json()["detail"]["code"] == "ref_invalid"
    assert gate(app, token, {"version": "1.0"}, branch="main").status_code == 422


def test_checks_are_isolated_append_only_and_scoped(
    app: FastAPI,
    enabled: tuple[User, str, dict[str, Any]],
    pg: dict[str, Engine],
    user: Any,
) -> None:
    admin, org_id, repo = enabled
    put(admin, org_id, "org/org", 0, [{**SAST, "mode": "enforce"}])
    gate(app, repo["ingest_token"], report("semgrep"), branch="main")
    other = user()
    other_org = other.post("/v1/orgs", {"name": "Outra"}).json()["id"]
    assert other.get(f"/v1/orgs/{other_org}/code/gate-checks").json() == []
    assert other.get(f"/v1/orgs/{org_id}/code/gate-checks").status_code in (403, 404)
    dev = user()
    join(admin, org_id, dev, "developer")
    assert dev.get(f"/v1/orgs/{org_id}/code/gate-checks").json() == []  # no assigned system
    with scoped_session(pg["app"], org_id=uuid.UUID(org_id)) as s:
        with pytest.raises(Exception, match="append-only|not allowed|denied"):
            s.execute(text("UPDATE gate_check SET decision = 'pass'"))
