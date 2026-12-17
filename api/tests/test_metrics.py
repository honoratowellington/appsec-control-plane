"""Findings dashboard: remediation deadlines (SLA), trend, time to fix, scope."""

import copy
import uuid
from collections.abc import Callable
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import Engine, text
from test_code import enabled, findings, ingest, report  # noqa: F401
from test_identity import User, app, idp, join, org, user  # noqa: F401

from acp.db import scoped_session

pytestmark = pytest.mark.db


def age(pg: dict[str, Engine], org_id: str, days: int, severity: str | None = None) -> None:
    """Pretend findings (and their detection) happened `days` ago."""
    with scoped_session(pg["migrator"], org_id=uuid.UUID(org_id)) as db:
        db.execute(text("ALTER TABLE finding_event DISABLE TRIGGER finding_event_append_only"))
        p = {"d": days, "o": org_id, "s": severity}
        db.execute(
            text(
                "UPDATE finding f SET first_seen_at = now() - make_interval(days => :d) "
                "WHERE f.org_id = :o AND (CAST(:s AS text) IS NULL OR f.severity = :s)"
            ),
            p,
        )
        db.execute(
            text(
                "UPDATE finding_event e SET occurred_at = now() - make_interval(days => :d) "
                "FROM finding f WHERE f.id = e.finding_id AND e.kind = 'detected' "
                "AND f.org_id = :o AND (CAST(:s AS text) IS NULL OR f.severity = :s)"
            ),
            p,
        )
        db.execute(text("ALTER TABLE finding_event ENABLE TRIGGER finding_event_append_only"))


def test_default_deadlines_overdue_filter_and_sort(
    app: FastAPI, enabled: tuple[User, str, dict[str, Any]], pg: dict[str, Engine]
) -> None:
    admin, org_id, repo = enabled
    sla = admin.get(f"/v1/orgs/{org_id}/findings/sla").json()
    assert sla["default"] and sla["days"] == {
        "critical": 7,
        "high": 30,
        "medium": 90,
        "low": 180,
        "info": None,
    }
    assert ingest(app, repo["ingest_token"], report("semgrep")).status_code == 201
    age(pg, org_id, 40, severity="high")
    page = findings(admin, org_id)
    due = {f["severity"]: f["due_at"] for f in page["items"]}
    assert due["high"] is not None and due["medium"] is not None
    overdue = findings(admin, org_id, overdue="true")
    assert [f["severity"] for f in overdue["items"]] == ["high"]
    assert findings(admin, org_id, sort="due")["items"][0]["severity"] == "high"
    m = admin.get(f"/v1/orgs/{org_id}/findings/metrics").json()
    assert (m["open"], m["overdue"], m["within_sla_pct"]) == (2, 1, 50.0)
    assert m["oldest_open_days"] >= 40
    high = next(x for x in m["by_severity"] if x["severity"] == "high")
    assert (high["open"], high["overdue"], high["sla_days"]) == (1, 1, 30)


def test_deadlines_are_versioned_audited_and_managers_only(
    enabled: tuple[User, str, dict[str, Any]], user: Callable[..., User]
) -> None:
    admin, org_id, _ = enabled
    days = {"critical": 3, "high": 15, "medium": 60, "low": None, "info": None}
    r = admin.c.put(
        f"/v1/orgs/{org_id}/findings/sla",
        json={"version": 0, "days": days},
        headers=admin.headers(),
    )
    assert r.status_code == 200, r.text
    assert r.json()["version"] == 1 and not r.json()["default"] and r.json()["days"] == days
    stale = admin.c.put(
        f"/v1/orgs/{org_id}/findings/sla",
        json={"version": 0, "days": days},
        headers=admin.headers(),
    )
    assert stale.status_code == 409
    bad = admin.c.put(
        f"/v1/orgs/{org_id}/findings/sla",
        json={"version": 1, "days": {**days, "high": 0}},
        headers=admin.headers(),
    )
    assert bad.status_code == 422
    dev = user()
    join(admin, org_id, dev, "developer")
    denied = dev.c.put(
        f"/v1/orgs/{org_id}/findings/sla", json={"version": 1, "days": days}, headers=dev.headers()
    )
    assert denied.status_code == 403
    assert dev.get(f"/v1/orgs/{org_id}/findings/sla").json()["days"]["critical"] == 3
    events = admin.get(f"/v1/orgs/{org_id}/audit", params={"action": "finding.sla_update"})
    assert events.json()[0]["detail"]["to"]["critical"] == 3


def test_trend_counts_new_and_fixed_per_week_and_time_to_fix(
    app: FastAPI,
    enabled: tuple[User, str, dict[str, Any]],
    pg: dict[str, Engine],
    user: Callable[..., User],
) -> None:
    admin, org_id, repo = enabled
    token = repo["ingest_token"]
    assert ingest(app, token, report("semgrep")).status_code == 201
    age(pg, org_id, 21)
    fixed = copy.deepcopy(report("semgrep"))
    fixed["runs"][0]["results"] = fixed["runs"][0]["results"][1:]  # first result is gone
    assert ingest(app, token, fixed).status_code == 201
    m = admin.get(f"/v1/orgs/{org_id}/findings/metrics", params={"weeks": 4}).json()
    assert len(m["trend"]) == 4 and m["weeks"] == 4
    assert (m["new_in_period"], m["fixed_in_period"], m["open"]) == (2, 1, 1)
    assert m["trend"][-1]["fixed"] == 1 and m["trend"][-1]["open"] == 1
    assert sum(1 for t in m["trend"] if t["new"]) == 1 and max(t["open"] for t in m["trend"]) == 2
    fixed_sev = next(x for x in m["by_severity"] if x["fixed_in_period"])
    assert fixed_sev["mean_days_to_fix"] >= 20
    # Developer without assigned systems: nothing to see, not someone else's numbers.
    dev = user()
    join(admin, org_id, dev, "developer")
    dm = dev.get(f"/v1/orgs/{org_id}/findings/metrics").json()
    assert dm["open"] == 0 and all(t["new"] == 0 for t in dm["trend"])
    other = user()
    other_org = other.post("/v1/orgs", {"name": "Outra"}).json()["id"]
    assert other.get(f"/v1/orgs/{other_org}/findings/metrics").json()["open"] == 0
    assert other.get(f"/v1/orgs/{org_id}/findings/metrics").status_code == 404
