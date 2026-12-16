"""Owner console segregation (IAM-04, OWN-01/02/05) and consultant grants (IAM-05)."""

import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from fake_idp import FakeIdp
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from test_identity import User, app, idp, join, org, user  # noqa: F401
from test_inventory import mk_asset, mk_system

from acp import cli
from acp.db import scoped_session

pytestmark = pytest.mark.db
HEAD = ScriptDirectory.from_config(
    Config(str(Path(__file__).parents[1] / "alembic.ini"))
).get_current_head()


@pytest.fixture()
def grant_role(pg: dict[str, Engine], monkeypatch: pytest.MonkeyPatch) -> Callable[..., None]:
    url = pg["migrator"].url.render_as_string(hide_password=False)
    monkeypatch.setenv("ACP_MIGRATION_DATABASE_URL", url)

    def run(u: User, role: str, action: str = "grant") -> None:
        assert cli.main(["platform-role", action, "--email", u.email, "--role", role]) == 0

    return run


@pytest.fixture()
def owner(user: Callable[..., User], grant_role: Callable[..., None]) -> User:
    u = user()
    grant_role(u, "platform_owner")
    return u


@pytest.fixture()
def consultant(user: Callable[..., User], grant_role: Callable[..., None]) -> User:
    u = user()
    grant_role(u, "consultant")
    return u


def grant(admin: User, org_id: str, who: User, **kw: Any) -> Any:
    body = {"email": who.email, "role": "appsec", "days": 30, "reason": "Revisão mensal de AppSec"}
    return admin.post(f"/v1/orgs/{org_id}/consultant-grants", {**body, **kw})


# --- Owner -----------------------------------------------------------------------------------


def test_console_hidden_from_non_owners(org: tuple[User, str], consultant: User) -> None:
    admin, _ = org
    for u in (admin, consultant):
        assert u.get("/v1/platform/overview").status_code == 404
        assert u.get("/v1/platform/customers").status_code == 404


def test_owner_needs_mfa(app: FastAPI, idp: FakeIdp, owner: User) -> None:
    c = TestClient(app, base_url="http://127.0.0.1")
    assert idp.login(c, owner.sub, owner.email, mfa=False).status_code == 303
    assert c.get("/v1/platform/overview").status_code == 403


def test_owner_sees_business_data_not_technical(org: tuple[User, str], owner: User) -> None:
    admin, org_id = org
    mk_system(admin, org_id, "Checkout Secreto")
    mk_asset(admin, org_id, kind="repository", name="secret-repo")
    customers = {c["org_id"]: c for c in owner.get("/v1/platform/customers").json()}
    mine = customers[org_id]
    assert mine["members_active"] == 1 and mine["systems_active"] == 1
    assert mine["assets_active"] == 1 and mine["contract"] is None
    assert mine["last_activity_at"] is not None
    body = owner.get("/v1/platform/customers").text
    assert "Checkout Secreto" not in body and "secret-repo" not in body
    ov = owner.get("/v1/platform/overview").json()
    assert ov["database"] == "ok" and ov["schema_version"] == HEAD
    assert ov["revenue"] == "not_available" and ov["costs"] == "not_available"
    # No tenant access at all: the platform role is not a membership.
    for path in ("", "/systems", "/assets", "/members", "/audit", "/policies", "/search?q=ch"):
        assert owner.get(f"/v1/orgs/{org_id}{path}").status_code == 404, path
    assert org_id not in {o["id"] for o in owner.get("/v1/me").json()["organizations"]}


def test_owner_db_context_cannot_read_technical_tables(
    pg: dict[str, Engine], org: tuple[User, str], owner: User
) -> None:
    admin, org_id = org
    mk_system(admin, org_id, "Hidden")
    with scoped_session(pg["app"], user_id=owner.id, platform="owner") as s:
        assert s.execute(text("SELECT count(*) FROM organization")).scalar_one() >= 1
        for table in ("system", "asset", "membership", "audit_event", "policy", "invitation"):
            assert s.execute(text(f"SELECT count(*) FROM {table}")).scalar_one() == 0, table  # noqa: S608


def test_app_role_cannot_grant_owner_even_in_owner_context(
    pg: dict[str, Engine], owner: User, user: Callable[..., User]
) -> None:
    other = user()
    with pytest.raises(Exception, match="row-level security"):
        with scoped_session(pg["app"], user_id=owner.id, platform="owner") as s:
            s.execute(
                text("INSERT INTO platform_role (user_id, role, granted_by) VALUES (:u, :r, 'x')"),
                {"u": other.id, "r": "platform_owner"},
            )


def test_contract_is_versioned_audited_and_independent_from_access(
    org: tuple[User, str], owner: User
) -> None:
    admin, org_id = org
    path = f"/v1/platform/customers/{org_id}/contract"
    body = {"status": "active", "plan": "Pilot", "starts_on": "2026-12-01", "ends_on": "2027-11-30"}
    r = owner.c.put(path, json={"base_version": 0, **body}, headers=owner.headers())
    assert r.status_code == 200, r.text
    assert r.json()["contract"]["version"] == 1
    stale = {"base_version": 0, **body, "status": "suspended"}
    assert owner.c.put(path, json=stale, headers=owner.headers()).status_code == 409
    bad = {"base_version": 1, **body, "ends_on": "2026-01-01"}
    assert owner.c.put(path, json=bad, headers=owner.headers()).status_code == 422
    r = owner.c.put(path, json={**stale, "base_version": 1}, headers=owner.headers())
    assert r.json()["contract"]["status"] == "suspended"
    # Suspending the contract does not cut the customer's access (OWN-02).
    assert admin.get(f"/v1/orgs/{org_id}/systems").status_code == 200
    actions = [e["action"] for e in owner.get("/v1/platform/audit").json()]
    assert actions.count("contract.update") >= 2
    assert (
        admin.c.put(path, json={"base_version": 2, **body}, headers=admin.headers()).status_code
        == 404
    )


def test_owner_manages_consultants_but_not_owners(
    owner: User, user: Callable[..., User], grant_role: Callable[..., None]
) -> None:
    c = user()
    r = owner.post("/v1/platform/staff", {"email": c.email, "role": "consultant"})
    assert r.status_code == 201, r.text
    assert (
        owner.post("/v1/platform/staff", {"email": c.email, "role": "consultant"}).status_code
        == 409
    )
    assert (
        owner.post("/v1/platform/staff", {"email": c.email, "role": "platform_owner"}).status_code
        == 422
    )
    assert (
        owner.post(
            "/v1/platform/staff", {"email": "nobody@example.com", "role": "consultant"}
        ).status_code
        == 422
    )
    assert owner.delete(f"/v1/platform/staff/{owner.id}/platform_owner").status_code == 403
    assert c.get("/v1/me").json()["platform_roles"] == ["consultant"]
    assert owner.delete(f"/v1/platform/staff/{c.id}/consultant").status_code == 204
    assert c.get("/v1/me").json()["platform_roles"] == []


# --- Consultant ------------------------------------------------------------------------------


def test_consultant_access_by_grant_is_scoped_and_audited(
    org: tuple[User, str], consultant: User, owner: User
) -> None:
    admin, org_id = org
    mk_system(admin, org_id, "Billing")
    # Platform role alone grants nothing.
    assert consultant.get(f"/v1/orgs/{org_id}/systems").status_code == 404
    r = grant(admin, org_id, consultant, role="auditor")
    assert r.status_code == 201, r.text
    g = r.json()
    assert g["status"] == "active" and g["email"] == consultant.email
    me = consultant.get("/v1/me").json()
    entry = next(o for o in me["organizations"] if o["id"] == org_id)
    assert entry["access"] == "consultant" and entry["role"] == "auditor"
    assert entry["access_expires_at"] is not None
    assert consultant.get(f"/v1/orgs/{org_id}/systems").status_code == 200
    # Auditor role: read only; and consultants never manage consultant access.
    assert consultant.post(f"/v1/orgs/{org_id}/systems", {"name": "x"}).status_code == 403
    assert grant(consultant, org_id, consultant).status_code == 403
    workspace = consultant.get("/v1/consultant/customers").json()
    assert [w["org_id"] for w in workspace] == [org_id]
    assert [p["org_id"] for p in owner.get("/v1/platform/portfolio").json()] == [org_id]
    actions = [e["action"] for e in admin.get(f"/v1/orgs/{org_id}/audit").json()]
    assert "consultant.grant" in actions
    assert actions.count("consultant.access") == 1  # throttled, not per request


def test_grant_validation(
    org: tuple[User, str], consultant: User, user: Callable[..., User]
) -> None:
    admin, org_id = org
    plain = user()
    assert grant(admin, org_id, plain).status_code == 422  # not a platform consultant
    assert grant(admin, org_id, consultant, days=91).status_code == 422
    assert grant(admin, org_id, consultant, reason="curto").status_code == 422
    assert grant(admin, org_id, consultant, role="org_admin").status_code == 422
    assert grant(admin, org_id, consultant).status_code == 201
    assert grant(admin, org_id, consultant).status_code == 409
    member = user()
    join(admin, org_id, member, "developer")


def test_only_admin_grants(
    org: tuple[User, str], consultant: User, user: Callable[..., User]
) -> None:
    admin, org_id = org
    sec = user()
    join(admin, org_id, sec, "appsec")
    assert grant(sec, org_id, consultant).status_code == 403
    assert sec.get(f"/v1/orgs/{org_id}/consultant-grants").status_code == 200


def test_revocation_and_expiry_cut_access(
    pg: dict[str, Engine],
    org: tuple[User, str],
    consultant: User,
    grant_role: Callable[..., None],
) -> None:
    admin, org_id = org
    gid = grant(admin, org_id, consultant).json()["id"]
    assert consultant.get(f"/v1/orgs/{org_id}/systems").status_code == 200
    assert admin.delete(f"/v1/orgs/{org_id}/consultant-grants/{gid}").status_code == 204
    assert consultant.get(f"/v1/orgs/{org_id}/systems").status_code == 404
    assert "consultant.revoke" in [
        e["action"] for e in admin.get(f"/v1/orgs/{org_id}/audit").json()
    ]
    # Expiry
    gid = grant(admin, org_id, consultant).json()["id"]
    with scoped_session(pg["app"], org_id=uuid.UUID(org_id)) as s:
        s.execute(
            text(
                "UPDATE consultant_grant SET created_at = now() - interval '2 days', "
                "expires_at = now() - interval '1 day' WHERE id = :g"
            ),
            {"g": gid},
        )
    assert consultant.get(f"/v1/orgs/{org_id}/systems").status_code == 404
    assert consultant.get("/v1/consultant/customers").json() == []
    statuses = {
        g["id"]: g["status"] for g in admin.get(f"/v1/orgs/{org_id}/consultant-grants").json()
    }
    assert statuses[gid] == "expired"
    # A new grant after expiry works; removing the platform role cuts it too.
    assert grant(admin, org_id, consultant).status_code == 201
    assert consultant.get(f"/v1/orgs/{org_id}/systems").status_code == 200
    grant_role(consultant, "consultant", "revoke")
    assert consultant.get(f"/v1/orgs/{org_id}/systems").status_code == 404


def test_consultant_always_needs_mfa(
    app: FastAPI, idp: FakeIdp, org: tuple[User, str], consultant: User
) -> None:
    admin, org_id = org
    admin.patch(f"/v1/orgs/{org_id}", {"mfa_required": False})
    assert grant(admin, org_id, consultant).status_code == 201
    c = TestClient(app, base_url="http://127.0.0.1")
    assert idp.login(c, consultant.sub, consultant.email, mfa=False).status_code == 303
    assert c.get(f"/v1/orgs/{org_id}/systems").status_code == 403


def test_workspace_hidden_from_non_consultants(org: tuple[User, str]) -> None:
    admin, _ = org
    assert admin.get("/v1/consultant/customers").status_code == 404
