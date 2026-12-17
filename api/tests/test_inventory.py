"""AST-01..06 and IAM-03 through the HTTP API with a real PostgreSQL."""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy import Engine, text
from test_identity import User, app, idp, join, org, user  # noqa: F401  (shared fixtures)

pytestmark = pytest.mark.db


def mk_system(u: User, org_id: str, name: str, **kw: Any) -> dict[str, Any]:
    r = u.post(f"/v1/orgs/{org_id}/systems", {"name": name, **kw})
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


def mk_asset(u: User, org_id: str, **kw: Any) -> dict[str, Any]:
    r = u.post(f"/v1/orgs/{org_id}/assets", kw)
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


def link(u: User, org_id: str, system_id: str, asset_id: str) -> int:
    return u.c.put(
        f"/v1/orgs/{org_id}/systems/{system_id}/assets/{asset_id}", headers=u.headers()
    ).status_code


# --- systems ------------------------------------------------------------------------------------


def test_system_lifecycle_and_audit(org: tuple[User, str]) -> None:
    admin, org_id = org
    s = mk_system(
        admin,
        org_id,
        "Payments",
        criticality="high",
        data_classification="confidential",
        business_owner_id=str(admin.id),
    )
    assert s["status"] == "active" and s["business_owner_id"] == str(admin.id)
    assert admin.post(f"/v1/orgs/{org_id}/systems", {"name": "payments"}).status_code == 409
    r = admin.patch(
        f"/v1/orgs/{org_id}/systems/{s['id']}", {"version": 1, "criticality": "critical"}
    )
    assert r.json()["criticality"] == "critical" and r.json()["version"] == 2
    assert (
        admin.patch(f"/v1/orgs/{org_id}/systems/{s['id']}", {"version": 1, "name": "x"}).status_code
        == 409
    )
    actions = [e["action"] for e in admin.get(f"/v1/orgs/{org_id}/audit").json()]
    assert {"system.create", "system.update"} <= set(actions)
    family = [e["action"] for e in admin.get(f"/v1/orgs/{org_id}/audit?action=system").json()]
    assert family and all(a.startswith("system.") for a in family)
    exact = admin.get(f"/v1/orgs/{org_id}/audit?action=system.update").json()
    assert [e["action"] for e in exact] == ["system.update"]
    for bad in ("system%", "sys.*", "a.b.c", "x" * 65):
        assert admin.get(f"/v1/orgs/{org_id}/audit", params={"action": bad}).status_code == 422


def test_owner_must_be_active_member(org: tuple[User, str], user: Callable[..., User]) -> None:
    admin, org_id = org
    stranger = user()
    r = admin.post(
        f"/v1/orgs/{org_id}/systems", {"name": "X", "technical_owner_id": str(stranger.id)}
    )
    assert r.status_code == 422 and r.json()["detail"]["code"] == "owner_not_member"


def test_ownership_history_is_preserved(
    org: tuple[User, str], user: Callable[..., User], pg: dict[str, Engine]
) -> None:
    admin, org_id = org
    a, b = user(), user()
    join(admin, org_id, a, "appsec")
    join(admin, org_id, b, "developer")
    s = mk_system(admin, org_id, "Ledger", technical_owner_id=str(a.id))
    admin.patch(
        f"/v1/orgs/{org_id}/systems/{s['id']}", {"version": 1, "technical_owner_id": str(b.id)}
    )
    admin.patch(f"/v1/orgs/{org_id}/systems/{s['id']}", {"version": 2, "technical_owner_id": None})
    hist = admin.get(f"/v1/orgs/{org_id}/systems/{s['id']}/owners/history").json()
    assert [h["user_id"] for h in hist] == [str(a.id), str(b.id), None]
    with pytest.raises(Exception, match="append-only"):
        with pg["migrator"].begin() as c:
            c.execute(text("SELECT set_config('app.org_id', :o, true)"), {"o": org_id})
            c.execute(text("UPDATE system_owner_event SET user_id = NULL"))


def test_decommission_is_not_a_fix_and_keeps_coverage_state(org: tuple[User, str]) -> None:
    admin, org_id = org
    s = mk_system(admin, org_id, "Legacy CRM")
    repo = mk_asset(admin, org_id, kind="repository", name="crm", external_id="github:acme/crm")
    link(admin, org_id, s["id"], repo["id"])
    path = f"/v1/orgs/{org_id}/systems/{s['id']}/decommission"
    assert admin.post(path, {"reason": "short", "version": 1}).status_code == 422
    r = admin.post(path, {"reason": "Replaced by the new CRM in 2026-Q4", "version": 1})
    assert r.json()["status"] == "decommissioned" and r.json()["decommissioned_at"]
    assert (
        admin.post(path, {"reason": "Replaced again for testing", "version": 2}).status_code == 409
    )
    asset = admin.get(f"/v1/orgs/{org_id}/assets", params={"q": "crm"}).json()[0]
    assert asset["coverage"] == "not_monitored" and asset["status"] == "active"
    assert link(admin, org_id, s["id"], repo["id"]) == 409  # no changes on decommissioned
    other = mk_asset(admin, org_id, kind="api", name="crm-api")
    assert link(admin, org_id, s["id"], other["id"]) == 409


# --- assets and M:N -----------------------------------------------------------------------------


def test_shared_asset_counted_once(org: tuple[User, str]) -> None:
    admin, org_id = org
    s1 = mk_system(admin, org_id, "Checkout")
    s2 = mk_system(admin, org_id, "Billing")
    lib = mk_asset(
        admin, org_id, kind="repository", name="shared-lib", external_id="github:acme/shared-lib"
    )
    mk_asset(admin, org_id, kind="repository", name="orphan", external_id="github:acme/orphan")
    assert link(admin, org_id, s1["id"], lib["id"]) == 204
    assert link(admin, org_id, s2["id"], lib["id"]) == 204
    summary = admin.get(f"/v1/orgs/{org_id}/inventory/summary").json()
    assert summary["assets_unique"] == 2
    assert summary["assets_shared"] == 1 and summary["assets_unlinked"] == 1
    assert summary["systems_unclassified"] == 2
    listed = admin.get(f"/v1/orgs/{org_id}/assets", params={"q": "shared"}).json()
    assert {s["name"] for s in listed[0]["systems"]} == {"Checkout", "Billing"}
    unlinked = admin.get(f"/v1/orgs/{org_id}/assets", params={"unlinked": True}).json()
    assert [a["name"] for a in unlinked] == ["orphan"]


def test_filter_unclassified_matches_summary(org: tuple[User, str]) -> None:
    admin, org_id = org
    mk_system(admin, org_id, "Full", criticality="high", data_classification="internal")
    mk_system(admin, org_id, "No data class", criticality="high")
    mk_system(admin, org_id, "Nothing")
    names = [s["name"] for s in admin.get(f"/v1/orgs/{org_id}/systems?unclassified=true").json()]
    assert names == ["No data class", "Nothing"]
    summary = admin.get(f"/v1/orgs/{org_id}/inventory/summary").json()
    assert summary["systems_unclassified"] == len(names)


def test_stable_identity_and_rename(org: tuple[User, str]) -> None:
    admin, org_id = org
    a = mk_asset(admin, org_id, kind="repository", name="api", external_id="github:acme/api")
    r = admin.post(
        f"/v1/orgs/{org_id}/assets",
        {"kind": "repository", "name": "api-copy", "external_id": "github:acme/api"},
    )
    assert r.status_code == 409
    r = admin.patch(f"/v1/orgs/{org_id}/assets/{a['id']}", {"version": 1, "name": "api-v2"})
    assert r.json()["name"] == "api-v2" and r.json()["external_id"] == "github:acme/api"
    assert r.json()["id"] == a["id"]


def test_monorepo_components(org: tuple[User, str]) -> None:
    admin, org_id = org
    repo = mk_asset(admin, org_id, kind="repository", name="mono", external_id="github:acme/mono")
    comp = mk_asset(
        admin, org_id, kind="component", name="web", parent_id=repo["id"], path="apps/web"
    )
    assert comp["external_id"] == "github:acme/mono#apps/web"
    api_asset = mk_asset(admin, org_id, kind="api", name="public-api")
    bad = [
        {"kind": "component", "name": "x", "path": "a"},
        {"kind": "component", "name": "x", "parent_id": repo["id"]},
        {"kind": "repository", "name": "x", "parent_id": repo["id"]},
    ]
    for body in bad:
        assert admin.post(f"/v1/orgs/{org_id}/assets", body).status_code == 422
    r = admin.post(
        f"/v1/orgs/{org_id}/assets",
        {"kind": "component", "name": "x", "parent_id": api_asset["id"], "path": "p"},
    )
    assert r.status_code == 422


def test_retire_asset_requires_reason_and_is_audited(org: tuple[User, str]) -> None:
    admin, org_id = org
    a = mk_asset(admin, org_id, kind="workload", name="batch-job")
    r = admin.post(
        f"/v1/orgs/{org_id}/assets/{a['id']}/retire",
        {"reason": "Job removed from scheduler", "version": 1},
    )
    assert r.json()["status"] == "retired" and r.json()["coverage"] == "not_monitored"
    assert admin.get(f"/v1/orgs/{org_id}/assets", params={"q": "batch"}).json() == []
    retired = admin.get(
        f"/v1/orgs/{org_id}/assets", params={"q": "batch", "status": "retired"}
    ).json()
    assert retired[0]["retire_reason"] == "Job removed from scheduler"


def test_unlink_keeps_history(org: tuple[User, str], pg: dict[str, Engine]) -> None:
    admin, org_id = org
    s = mk_system(admin, org_id, "Search")
    a = mk_asset(admin, org_id, kind="application", name="search-ui")
    link(admin, org_id, s["id"], a["id"])
    path = f"/v1/orgs/{org_id}/systems/{s['id']}/assets/{a['id']}"
    assert admin.delete(path).status_code == 204
    assert admin.delete(path).status_code == 404
    assert link(admin, org_id, s["id"], a["id"]) == 204
    with pg["migrator"].begin() as c:
        c.execute(text("SELECT set_config('app.org_id', :o, true)"), {"o": org_id})
        rows = (
            c.execute(
                text(
                    "SELECT unlinked_at IS NULL FROM system_asset WHERE system_id = :s ORDER BY id"
                ),
                {"s": s["id"]},
            )
            .scalars()
            .all()
        )
    assert rows == [False, True]


# --- roles and developer scope (IAM-03) ---------------------------------------------------------


@pytest.mark.parametrize(
    "role,can_manage",
    [("appsec", True), ("auditor", False), ("developer", False), ("billing", False)],
)
def test_inventory_permissions(
    org: tuple[User, str], user: Callable[..., User], role: str, can_manage: bool
) -> None:
    admin, org_id = org
    m = user()
    join(admin, org_id, m, role)
    r = m.post(f"/v1/orgs/{org_id}/systems", {"name": f"by-{role}"})
    assert r.status_code == (201 if can_manage else 403)
    r = m.post(f"/v1/orgs/{org_id}/assets", {"kind": "api", "name": f"api-{role}"})
    assert r.status_code == (201 if can_manage else 403)
    expected_read = 403 if role == "billing" else 200
    assert m.get(f"/v1/orgs/{org_id}/systems").status_code == expected_read
    assert m.get(f"/v1/orgs/{org_id}/assets").status_code == expected_read


def test_developer_sees_only_assigned_systems(
    org: tuple[User, str], user: Callable[..., User]
) -> None:
    admin, org_id = org
    dev = user()
    join(admin, org_id, dev, "developer")
    mine = mk_system(admin, org_id, "Mine")
    other = mk_system(admin, org_id, "Other")
    repo = mk_asset(admin, org_id, kind="repository", name="mine-repo", external_id="gh:mine")
    comp = mk_asset(admin, org_id, kind="component", name="svc", parent_id=repo["id"], path="svc")
    secret = mk_asset(admin, org_id, kind="repository", name="other-repo", external_id="gh:other")
    link(admin, org_id, mine["id"], repo["id"])
    link(admin, org_id, other["id"], secret["id"])

    assert dev.get(f"/v1/orgs/{org_id}/systems").json() == []
    assert dev.get(f"/v1/orgs/{org_id}/assets").json() == []
    assign = f"/v1/orgs/{org_id}/systems/{mine['id']}/assignments/{dev.id}"
    assert admin.c.put(assign, headers=admin.headers()).status_code == 204

    assert [s["name"] for s in dev.get(f"/v1/orgs/{org_id}/systems").json()] == ["Mine"]
    detail = dev.get(f"/v1/orgs/{org_id}/systems/{mine['id']}").json()
    assert detail["assignees"] == [{"user_id": str(dev.id), "email": dev.email}]
    assert [a["name"] for a in detail["assets"]] == ["mine-repo"]
    names = {a["name"] for a in dev.get(f"/v1/orgs/{org_id}/assets").json()}
    assert names == {"mine-repo", "svc"} and comp["id"]
    # A shared asset must not reveal the names of systems outside the developer's scope.
    link(admin, org_id, other["id"], repo["id"])
    shared = next(
        a for a in dev.get(f"/v1/orgs/{org_id}/assets").json() if a["name"] == "mine-repo"
    )
    assert [s["name"] for s in shared["systems"]] == ["Mine"]
    assert dev.get(f"/v1/orgs/{org_id}/inventory/summary").json()["assets_shared"] == 0
    assert dev.get(f"/v1/orgs/{org_id}/systems/{other['id']}").status_code == 404
    assert dev.get(f"/v1/orgs/{org_id}/systems/{other['id']}/owners/history").status_code == 404
    summary = dev.get(f"/v1/orgs/{org_id}/inventory/summary").json()
    assert summary["systems_active"] == 1 and summary["assets_unique"] == 2
    # Cannot self-assign.
    r = dev.c.put(
        f"/v1/orgs/{org_id}/systems/{other['id']}/assignments/{dev.id}", headers=dev.headers()
    )
    assert r.status_code == 403
    assert admin.delete(assign).status_code == 204
    assert dev.get(f"/v1/orgs/{org_id}/systems").json() == []


def test_assignment_requires_member(org: tuple[User, str], user: Callable[..., User]) -> None:
    admin, org_id = org
    s = mk_system(admin, org_id, "Assign")
    outsider = user()
    r = admin.c.put(
        f"/v1/orgs/{org_id}/systems/{s['id']}/assignments/{outsider.id}", headers=admin.headers()
    )
    assert r.status_code == 422


# --- tenant isolation ---------------------------------------------------------------------------


def test_cross_org_inventory_isolation(
    org: tuple[User, str], user: Callable[..., User], pg: dict[str, Engine]
) -> None:
    admin_a, org_a = org
    admin_b = user()
    org_b = admin_b.post("/v1/orgs", {"name": "Org B inv"}).json()["id"]
    sys_b = mk_system(admin_b, org_b, "B system")
    asset_b = mk_asset(admin_b, org_b, kind="api", name="b-api")
    sys_a = mk_system(admin_a, org_a, "A system")

    assert admin_a.get(f"/v1/orgs/{org_b}/systems").status_code == 404
    # Own org path with the other org's ids.
    assert admin_a.get(f"/v1/orgs/{org_a}/systems/{sys_b['id']}").status_code == 404
    assert link(admin_a, org_a, sys_a["id"], asset_b["id"]) == 404
    r = admin_a.post(
        f"/v1/orgs/{org_a}/assets",
        {"kind": "component", "name": "x", "parent_id": asset_b["id"], "path": "p"},
    )
    assert r.status_code == 404
    # Even bypassing the API, the database refuses a cross-org link.
    with pytest.raises(Exception, match="another organization|row-level security"):
        with pg["app"].begin() as c:
            c.execute(text("SELECT set_config('app.org_id', :o, true)"), {"o": org_a})
            c.execute(
                text(
                    "INSERT INTO system_asset (org_id, system_id, asset_id, linked_by) "
                    "VALUES (:o, :s, :a, :u)"
                ),
                {"o": org_a, "s": sys_a["id"], "a": asset_b["id"], "u": str(admin_a.id)},
            )
    assert uuid.UUID(sys_b["id"])
