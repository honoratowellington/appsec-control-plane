"""Company login (SAML brokered by Keycloak, ADR-0023): routing, domains, required, MFA."""

import uuid
from collections.abc import Callable

import pytest
from fake_idp import FakeIdp
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from test_identity import User, app, idp, join, org, user  # noqa: F401

from acp import cli

pytestmark = pytest.mark.db
REASON = "Contrato Enterprise (teste)"


@pytest.fixture()
def run(pg: dict[str, Engine], monkeypatch: pytest.MonkeyPatch) -> Callable[..., int]:
    monkeypatch.setenv(
        "ACP_MIGRATION_DATABASE_URL", pg["migrator"].url.render_as_string(hide_password=False)
    )
    return lambda *argv: cli.main(list(argv))


def alias() -> str:
    return f"acme-{uuid.uuid4().hex[:8]}"


def domain() -> str:
    return f"acme-{uuid.uuid4().hex[:8]}.com.br"


def sso_user(app: FastAPI, idp: FakeIdp, email: str, idp_alias: str, **kw: object) -> User:
    return User(app, idp, email=email, broker=idp_alias, sso=email, mfa=False, **kw)


def test_login_routes_to_the_company_idp(
    org: tuple[User, str], idp: FakeIdp, app: FastAPI, run: Callable[..., int]
) -> None:
    admin, org_id = org
    a, d = alias(), domain()
    assert (
        run("sso", "set", "--org-id", org_id, "--alias", a, "--domains", d, "--reason", REASON) == 0
    )
    u = sso_user(app, idp, f"ana@{d}", a)
    assert idp.last_authorize["kc_idp_hint"] == [a]
    # An unknown domain never reaches the IdP.
    r = u.c.get("/auth/login", params={"sso": "x@unknown.example"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].endswith("login_error=sso_unknown")
    # Login without SSO: no hint.
    User(app, idp)
    assert "kc_idp_hint" not in idp.last_authorize
    assert admin.get(f"/v1/orgs/{org_id}").json()["sso"] == {
        "domains": [d],
        "required": False,
        "idp_mfa": False,
    }
    actions = [e["action"] for e in admin.get(f"/v1/orgs/{org_id}/audit").json()]
    assert "org.sso_set" in actions


def test_company_idp_cannot_sign_in_other_domains(
    org: tuple[User, str], idp: FakeIdp, app: FastAPI, run: Callable[..., int]
) -> None:
    _, org_id = org
    a, d = alias(), domain()
    assert (
        run("sso", "set", "--org-id", org_id, "--alias", a, "--domains", d, "--reason", REASON) == 0
    )
    browser = TestClient(app, base_url="http://127.0.0.1")
    r = idp.login(browser, "victim", "ceo@other-company.example", broker=a, mfa=False)
    assert r.status_code == 303 and r.headers["location"].endswith("login_error=sso_domain")
    assert browser.get("/v1/me").status_code == 401
    # An IdP alias tied to no organization is refused too.
    r = idp.login(browser, "victim", f"x@{d}", broker="not-configured", mfa=False)
    assert r.headers["location"].endswith("login_error=sso_domain")


def test_required_and_mfa_by_the_company_idp(
    org: tuple[User, str],
    idp: FakeIdp,
    app: FastAPI,
    user: Callable[..., User],
    run: Callable[..., int],
) -> None:
    admin, org_id = org
    a, d = alias(), domain()
    args = ["sso", "set", "--org-id", org_id, "--alias", a, "--domains", d, "--reason", REASON]
    assert run(*args) == 0
    member = sso_user(app, idp, f"bia@{d}", a)
    join(admin, org_id, member, "appsec")
    path = f"/v1/orgs/{org_id}/systems"
    # The org requires MFA and the company IdP's MFA is not trusted yet.
    assert member.get(path).json()["detail"]["code"] == "mfa_required"
    assert run(*args, "--idp-mfa") == 0
    assert member.get(path).status_code == 200
    # The same session in another org that requires MFA: the company IdP does not count there.
    other_admin = user()
    other = other_admin.post("/v1/orgs", {"name": "Outra"}).json()["id"]
    join(other_admin, other, member, "developer")
    assert member.get(f"/v1/orgs/{other}/systems").json()["detail"]["code"] == "mfa_required"

    # Required: the admin signed in with password + TOTP, not via the company IdP.
    assert run(*args, "--idp-mfa", "--required") == 0
    assert admin.get(path).json()["detail"]["code"] == "sso_required"
    assert member.get(path).status_code == 200
    assert run("sso", "show", "--org-id", org_id) == 0
    assert run("sso", "clear", "--org-id", org_id, "--reason", REASON) == 0
    assert admin.get(path).status_code == 200
    assert member.get(path).json()["detail"]["code"] == "mfa_required"


def test_cli_validation_and_domain_ownership(
    org: tuple[User, str], user: Callable[..., User], run: Callable[..., int]
) -> None:
    _, org_id = org
    other = user().post("/v1/orgs", {"name": "Outra"}).json()["id"]
    d = domain()
    ok = ["--domains", d, "--reason", REASON]
    assert run("sso", "set", "--org-id", org_id, "--alias", alias(), *ok) == 0
    # The same domain cannot belong to two organizations.
    assert run("sso", "set", "--org-id", other, "--alias", alias(), *ok) == 2
    assert (
        run(
            "sso",
            "set",
            "--org-id",
            other,
            "--alias",
            "Bad Alias!",
            "--domains",
            domain(),
            "--reason",
            REASON,
        )
        == 2
    )
    assert (
        run(
            "sso",
            "set",
            "--org-id",
            other,
            "--alias",
            alias(),
            "--domains",
            "not a domain",
            "--reason",
            REASON,
        )
        == 2
    )
    assert run("sso", "set", "--org-id", "nope", "--alias", alias(), *ok) == 2
    assert run("sso", "show", "--org-id", str(uuid.uuid4())) == 2
    with pytest.raises(SystemExit):
        run("sso", "set", "--org-id", org_id, "--reason", REASON)
    with pytest.raises(SystemExit):
        run("sso", "clear", "--org-id", org_id)
    assert run("sso", "clear", "--org-id", other, "--reason", REASON) == 0


def test_runtime_role_cannot_write_sso(org: tuple[User, str], pg: dict[str, Engine]) -> None:
    _, org_id = org
    with pg["app"].begin() as c:
        c.execute(text("SELECT set_config('app.org_id', :o, true)"), {"o": org_id})
        with pytest.raises(Exception, match="permission denied"):
            c.execute(
                text(
                    "INSERT INTO org_sso (org_id, idp_alias, domains, updated_by) "
                    "VALUES (:o, 'evil', ARRAY['evil.example'], 'x')"
                ),
                {"o": org_id},
            )
