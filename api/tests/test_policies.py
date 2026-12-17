"""Policy Center through the HTTP API (POL in config-only mode, ADR-0013)."""

from collections.abc import Callable
from typing import Any

import pytest
from test_identity import User, app, idp, join, org, user  # noqa: F401
from test_inventory import link, mk_asset, mk_system

pytestmark = pytest.mark.db

CRIT_HIGH = {"module": "sca", "severities": ["CRITICAL", "HIGH"], "branches": ["main", "develop"]}


def put(u: User, org_id: str, scope: str, base: int, rules: list[dict[str, Any]], **kw: Any) -> Any:
    return u.c.put(
        f"/v1/orgs/{org_id}/policies/{scope}",
        json={"base_version": base, "rules": rules, **kw},
        headers=u.headers(),
    )


def test_org_policy_versions_and_audit(org: tuple[User, str]) -> None:
    admin, org_id = org
    empty = admin.get(f"/v1/orgs/{org_id}/policies/org/org").json()
    assert empty["version"] == 0 and empty["rules"] == [] and empty["state"] == "desired_only"
    r = put(admin, org_id, "org/org", 0, [CRIT_HIGH], comment="initial")
    assert r.status_code == 200, r.text
    assert r.json()["version"] == 1 and r.json()["state"] == "desired_only"
    assert put(admin, org_id, "org/org", 0, [CRIT_HIGH]).status_code == 409
    rule2 = {**CRIT_HIGH, "severities": ["CRITICAL"]}
    assert put(admin, org_id, "org/org", 1, [rule2]).json()["version"] == 2
    versions = admin.get(f"/v1/orgs/{org_id}/policies/org/org/versions").json()
    assert [v["version"] for v in versions] == [2, 1]
    assert versions[1]["rules"][0]["severities"] == ["CRITICAL", "HIGH"]
    events = [
        e for e in admin.get(f"/v1/orgs/{org_id}/audit").json() if e["action"] == "policy.version"
    ]
    assert events[0]["detail"]["state"] == "desired_only" and events[0]["detail"]["version"] == 2


def test_high_only_requires_explicit_confirmation(org: tuple[User, str]) -> None:
    admin, org_id = org
    high = {**CRIT_HIGH, "severities": ["HIGH"]}
    r = put(admin, org_id, "org/org", 0, [high])
    assert r.status_code == 422
    assert r.json()["detail"] == {"code": "high_only_requires_confirmation", "modules": ["sca"]}
    r = put(admin, org_id, "org/org", 0, [high], confirm_high_only=True)
    assert r.status_code == 200 and r.json()["rules"][0]["severities"] == ["HIGH"]
    events = admin.get(f"/v1/orgs/{org_id}/audit").json()
    assert next(e for e in events if e["action"] == "policy.version")["detail"][
        "high_only_confirmed"
    ] == ["sca"]


@pytest.mark.parametrize(
    "bad",
    [
        {**CRIT_HIGH, "severities": ["MEDIUM"]},
        {**CRIT_HIGH, "severities": []},
        {**CRIT_HIGH, "branches": []},
        {**CRIT_HIGH, "branches": ["../etc"]},
        {**CRIT_HIGH, "module": "dast"},
        {**CRIT_HIGH, "extra": 1},
    ],
)
def test_invalid_rules_rejected(org: tuple[User, str], bad: dict[str, Any]) -> None:
    admin, org_id = org
    r = put(admin, org_id, "org/org", 0, [bad])
    assert r.status_code == 422 and r.json()["detail"]["code"] == "invalid_rules"


def test_enforce_mode_is_audited_and_refused_without_a_scanner(org: tuple[User, str]) -> None:
    admin, org_id = org
    r = put(admin, org_id, "org/org", 0, [{**CRIT_HIGH, "mode": "enforce"}])
    assert r.status_code == 200 and r.json()["rules"][0]["mode"] == "enforce"
    events = admin.get(f"/v1/orgs/{org_id}/audit", params={"action": "policy"}).json()
    assert events[0]["detail"]["enforced"] == ["sca"]
    # No scanner feeds container images yet: a blocking rule there would never block.
    r = put(admin, org_id, "org/org", 1, [{**CRIT_HIGH, "module": "container", "mode": "enforce"}])
    assert r.status_code == 422 and r.json()["detail"]["code"] == "enforcement_unavailable"


def test_effective_policy_precedence_and_shared_assets(org: tuple[User, str]) -> None:
    admin, org_id = org
    s1 = mk_system(admin, org_id, "Pay")
    s2 = mk_system(admin, org_id, "Ship")
    lib = mk_asset(admin, org_id, kind="repository", name="lib", external_id="gh:lib")
    link(admin, org_id, s1["id"], lib["id"])
    link(admin, org_id, s2["id"], lib["id"])
    put(admin, org_id, "org/org", 0, [CRIT_HIGH, {**CRIT_HIGH, "module": "sast"}])
    put(admin, org_id, f"system/{s1['id']}", 0, [{**CRIT_HIGH, "severities": ["CRITICAL"]}])
    put(
        admin,
        org_id,
        f"asset/{lib['id']}",
        0,
        [{**CRIT_HIGH, "module": "sast", "branches": ["release/*"]}],
    )
    eff = admin.get(f"/v1/orgs/{org_id}/policies/effective", params={"asset_id": lib["id"]}).json()
    assert eff["state"] == "desired_only"
    by_system = {c["system_name"]: {m["module"]: m for m in c["modules"]} for c in eff["contexts"]}
    assert by_system["Pay"]["sca"]["source"] == "system"
    assert by_system["Pay"]["sca"]["rule"]["severities"] == ["CRITICAL"]
    assert by_system["Ship"]["sca"]["source"] == "org"
    assert by_system["Pay"]["sast"]["source"] == "asset"
    assert by_system["Ship"]["secrets"]["rule"] is None
    sys_eff = admin.get(
        f"/v1/orgs/{org_id}/policies/effective", params={"system_id": s2["id"]}
    ).json()
    assert {m["module"]: m["source"] for m in sys_eff["contexts"][0]["modules"]}["sca"] == "org"
    assert admin.get(f"/v1/orgs/{org_id}/policies/effective").status_code == 422
    listed = admin.get(f"/v1/orgs/{org_id}/policies").json()
    assert [p["scope_type"] for p in listed] == ["org", "system", "asset"]


def test_templates_available(org: tuple[User, str]) -> None:
    admin, org_id = org
    t = admin.get(f"/v1/orgs/{org_id}/policy-templates").json()
    assert t[0]["id"] == "recommended"
    r = put(admin, org_id, "org/org", 0, t[0]["rules"], comment="template")
    assert r.status_code == 200 and len(r.json()["rules"]) == 4


@pytest.mark.parametrize(
    "role,can_write",
    [("appsec", True), ("auditor", False), ("developer", False), ("billing", False)],
)
def test_policy_permissions(
    org: tuple[User, str], user: Callable[..., User], role: str, can_write: bool
) -> None:
    admin, org_id = org
    m = user()
    join(admin, org_id, m, role)
    r = put(m, org_id, "org/org", 0, [CRIT_HIGH])
    assert r.status_code == (200 if can_write else 403)
    assert m.get(f"/v1/orgs/{org_id}/policies/org/org").status_code == (
        403 if role == "billing" else 200
    )


def test_developer_sees_only_scoped_policies(
    org: tuple[User, str], user: Callable[..., User]
) -> None:
    admin, org_id = org
    dev = user()
    join(admin, org_id, dev, "developer")
    mine = mk_system(admin, org_id, "Mine")
    other = mk_system(admin, org_id, "Other")
    admin.c.put(
        f"/v1/orgs/{org_id}/systems/{mine['id']}/assignments/{dev.id}", headers=admin.headers()
    )
    for s in (mine, other):
        put(admin, org_id, f"system/{s['id']}", 0, [CRIT_HIGH])
    names = {p["scope_name"] for p in dev.get(f"/v1/orgs/{org_id}/policies").json()}
    assert names == {"Mine"}
    assert dev.get(f"/v1/orgs/{org_id}/policies/system/{other['id']}").status_code == 404
    assert (
        dev.get(
            f"/v1/orgs/{org_id}/policies/effective", params={"system_id": other["id"]}
        ).status_code
        == 404
    )


def test_policy_cannot_target_other_org_or_retired_scope(
    org: tuple[User, str], user: Callable[..., User]
) -> None:
    admin, org_id = org
    admin_b = user()
    org_b = admin_b.post("/v1/orgs", {"name": "Org B pol"}).json()["id"]
    sys_b = mk_system(admin_b, org_b, "B")
    assert put(admin, org_id, f"system/{sys_b['id']}", 0, [CRIT_HIGH]).status_code == 404
    assert put(admin, org_id, "system/not-a-uuid", 0, [CRIT_HIGH]).status_code == 404
    assert put(admin, org_id, "org/other", 0, [CRIT_HIGH]).status_code == 404
    s = mk_system(admin, org_id, "Old")
    admin.post(
        f"/v1/orgs/{org_id}/systems/{s['id']}/decommission",
        {"reason": "Retired for the policy test", "version": 1},
    )
    assert put(admin, org_id, f"system/{s['id']}", 0, [CRIT_HIGH]).status_code == 409
    # Org B's policy is unaffected and invisible to org A.
    assert admin_b.get(f"/v1/orgs/{org_b}/policies").json() == []
