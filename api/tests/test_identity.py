"""IAM-01/02/03, SEC-01/04/06 behaviour through the HTTP API with a real PostgreSQL."""

import uuid
from collections.abc import Callable, Iterator
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx2
import pytest
from fake_idp import CLIENT_ID, CLIENT_SECRET, ISSUER, FakeIdp
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from acp.config import Settings
from acp.main import create_app
from acp.oidc import OidcClient

pytestmark = pytest.mark.db
ORIGIN = "http://127.0.0.1:5173"


@pytest.fixture(scope="module")
def idp() -> FakeIdp:
    return FakeIdp()


@pytest.fixture(scope="module")
def app(pg: dict[str, Engine], idp: FakeIdp) -> FastAPI:
    settings = Settings(
        public_url=ORIGIN,
        oidc_issuer=ISSUER,
        oidc_client_id=CLIENT_ID,
        oidc_client_secret=CLIENT_SECRET,
    )
    oidc = OidcClient(
        ISSUER,
        CLIENT_ID,
        CLIENT_SECRET,
        settings.redirect_uri,
        http=httpx2.Client(transport=idp.transport),
    )
    return create_app(settings, engine=pg["app"], oidc=oidc)


class User:
    """A browser: its own cookie jar, sends Origin and CSRF header like the SPA."""

    def __init__(self, app: FastAPI, idp: FakeIdp, **login: Any) -> None:
        self.c = TestClient(app, base_url="http://127.0.0.1")
        self.sub = f"user-{uuid.uuid4().hex[:8]}"
        self.email = login.pop("email", f"{self.sub}@example.com")
        r = idp.login(self.c, self.sub, self.email, **login)
        assert r.status_code == 303, r.text
        self.id = uuid.UUID(self.get("/v1/me").json()["id"])

    def headers(self) -> dict[str, str]:
        return {"Origin": ORIGIN, "X-CSRF-Token": self.c.cookies.get("acp_csrf", "")}

    def get(self, path: str, **kw: Any) -> httpx2.Response:
        return self.c.get(path, **kw)

    def post(self, path: str, json: Any = None) -> httpx2.Response:
        return self.c.post(path, json=json, headers=self.headers())

    def patch(self, path: str, json: Any) -> httpx2.Response:
        return self.c.patch(path, json=json, headers=self.headers())

    def delete(self, path: str) -> httpx2.Response:
        return self.c.delete(path, headers=self.headers())


@pytest.fixture()
def user(app: FastAPI, idp: FakeIdp) -> Callable[..., User]:
    return lambda **kw: User(app, idp, **kw)


@pytest.fixture()
def org(user: Callable[..., User]) -> Iterator[tuple[User, str]]:
    admin = user()
    r = admin.post("/v1/orgs", {"name": "Synthetic Org"})
    assert r.status_code == 201, r.text
    yield admin, r.json()["id"]


def join(admin: User, org_id: str, member: User, role: str) -> None:
    r = admin.post(f"/v1/orgs/{org_id}/invitations", {"email": member.email, "role": role})
    assert r.status_code == 201, r.text
    r = member.post("/v1/invitations/accept", {"token": r.json()["token"]})
    assert r.status_code == 200, r.text


# --- authentication -----------------------------------------------------------------------------


def test_unauthenticated_is_rejected(app: FastAPI) -> None:
    c = TestClient(app, base_url="http://127.0.0.1")
    assert c.get("/v1/me").status_code == 401
    c.cookies.set("acp_session", "forged-session-value")
    assert c.get("/v1/me").status_code == 401


def test_login_sets_hardened_cookies(app: FastAPI, idp: FakeIdp) -> None:
    c = TestClient(app, base_url="http://127.0.0.1")
    r = idp.login(c, "cookie-user", "cookie@example.com")
    cookies = r.headers.get_list("set-cookie")
    session = next(h for h in cookies if h.startswith("acp_session="))
    assert "HttpOnly" in session and "SameSite=lax" in session and "Path=/" in session
    assert r.headers["location"] == f"{ORIGIN}/"


def test_login_state_cannot_be_replayed(app: FastAPI, idp: FakeIdp) -> None:
    c = TestClient(app, base_url="http://127.0.0.1")
    r = c.get("/auth/login", follow_redirects=False)
    state = parse_qs(urlparse(r.headers["location"]).query)["state"][0]
    assert (
        c.get(
            "/auth/callback", params={"state": state, "error": "x"}, follow_redirects=False
        ).status_code
        == 303
    )
    assert (
        c.get(
            "/auth/callback", params={"state": state, "code": "x"}, follow_redirects=False
        ).status_code
        == 400
    )
    assert (
        c.get(
            "/auth/callback", params={"state": "unknown", "code": "x"}, follow_redirects=False
        ).status_code
        == 400
    )


@pytest.mark.parametrize(
    "tamper",
    [
        {"nonce": "other"},
        {"aud": "another-client"},
        {"iss": "https://evil.test"},
        {"exp": 1000},
        {"azp": "another-client"},
        {"email": None},
    ],
)
def test_invalid_id_token_is_rejected(app: FastAPI, idp: FakeIdp, tamper: dict[str, Any]) -> None:
    c = TestClient(app, base_url="http://127.0.0.1")
    r = idp.login(c, "tamper", "tamper@example.com", tamper=tamper)
    assert r.status_code == 401
    assert "acp_session" not in c.cookies


def test_token_signed_by_unknown_key_is_rejected(app: FastAPI, idp: FakeIdp) -> None:
    impostor = FakeIdp()
    c = TestClient(app, base_url="http://127.0.0.1")
    r = c.get("/auth/login", follow_redirects=False)
    q = parse_qs(urlparse(r.headers["location"]).query)
    token = impostor.sign(
        {
            "iss": ISSUER,
            "aud": CLIENT_ID,
            "sub": "x",
            "iat": 1,
            "exp": 9e9,
            "nonce": q["nonce"][0],
            "email": "x@example.com",
        }
    )
    with pytest.raises(Exception, match="invalid id_token"):
        app.state.oidc.verify(token, q["nonce"][0])


@pytest.mark.parametrize(
    "bad", ["//evil.test/x", "https://evil.test", "/\\evil.test", "javascript:x"]
)
def test_next_path_cannot_redirect_off_site(app: FastAPI, idp: FakeIdp, bad: str) -> None:
    c = TestClient(app, base_url="http://127.0.0.1")
    r = idp.login(c, f"redir-{uuid.uuid4().hex[:6]}", "r@example.com", next_path=bad)
    assert r.headers["location"] == f"{ORIGIN}/"


def test_logout_revokes_session(user: Callable[..., User]) -> None:
    u = user()
    assert u.post("/auth/logout").status_code == 204
    u.c.cookies.clear()
    assert u.get("/v1/me").status_code == 401


def test_logout_session_cannot_be_reused(user: Callable[..., User]) -> None:
    u = user()
    raw = u.c.cookies.get("acp_session")
    headers = u.headers()
    assert u.post("/auth/logout").status_code == 204
    u.c.cookies.set("acp_session", raw)
    assert u.c.get("/v1/me", headers=headers).status_code == 401


# --- CSRF / origin ------------------------------------------------------------------------------


def test_mutation_without_csrf_token_rejected(user: Callable[..., User]) -> None:
    u = user()
    r = u.c.post("/v1/orgs", json={"name": "x"}, headers={"Origin": ORIGIN})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "csrf_rejected"
    r = u.c.post(
        "/v1/orgs", json={"name": "x"}, headers={"Origin": ORIGIN, "X-CSRF-Token": "wrong"}
    )
    assert r.status_code == 403


def test_mutation_from_foreign_origin_rejected(user: Callable[..., User]) -> None:
    u = user()
    for origin in (None, "https://evil.test", "null"):
        h = u.headers()
        if origin is None:
            h.pop("Origin")
        else:
            h["Origin"] = origin
        r = u.c.post("/v1/orgs", json={"name": "x"}, headers=h)
        assert r.status_code == 403 and r.json()["detail"]["code"] == "origin_rejected"


def test_unknown_fields_rejected(user: Callable[..., User]) -> None:
    u = user()
    r = u.post("/v1/orgs", {"name": "x", "id": str(uuid.uuid4())})
    assert r.status_code == 422


# --- organization and roles ---------------------------------------------------------------------


def test_creator_becomes_admin_and_action_is_audited(org: tuple[User, str]) -> None:
    admin, org_id = org
    me = admin.get("/v1/me").json()
    assert [o["role"] for o in me["organizations"]] == ["org_admin"]
    events = admin.get(f"/v1/orgs/{org_id}/audit").json()
    assert events[-1]["action"] == "org.create" and events[-1]["actor"] == str(admin.id)


def test_mfa_required_by_default(user: Callable[..., User]) -> None:
    u = user(mfa=False)
    org_id = u.post("/v1/orgs", {"name": "No MFA"}).json()["id"]
    r = u.get(f"/v1/orgs/{org_id}")
    assert r.status_code == 403 and r.json()["detail"]["code"] == "mfa_required"


def test_mfa_policy_can_be_relaxed_by_admin_with_mfa(
    org: tuple[User, str], user: Callable[..., User]
) -> None:
    admin, org_id = org
    dev = user(mfa=False)
    join(admin, org_id, dev, "developer")
    assert dev.get(f"/v1/orgs/{org_id}").status_code == 403
    assert admin.patch(f"/v1/orgs/{org_id}", {"mfa_required": False}).status_code == 200
    assert dev.get(f"/v1/orgs/{org_id}").status_code == 200
    actions = [e["action"] for e in admin.get(f"/v1/orgs/{org_id}/audit").json()]
    assert "org.update" in actions


ROLE_MATRIX = {
    # role: (members, invite, audit, update org)
    "org_admin": (200, 201, 200, 200),
    "appsec": (200, 403, 200, 403),
    "developer": (403, 403, 403, 403),
    "auditor": (200, 403, 200, 403),
    "billing": (403, 403, 403, 403),
}


@pytest.mark.parametrize("role", list(ROLE_MATRIX))
def test_role_permissions_enforced_server_side(
    org: tuple[User, str], user: Callable[..., User], role: str
) -> None:
    admin, org_id = org
    member = user()
    join(admin, org_id, member, role)
    members, invite, audit, update = ROLE_MATRIX[role]
    assert member.get(f"/v1/orgs/{org_id}").status_code == 200
    assert member.get(f"/v1/orgs/{org_id}/members").status_code == members
    r = member.post(
        f"/v1/orgs/{org_id}/invitations", {"email": "n@example.com", "role": "developer"}
    )
    assert r.status_code == invite
    assert member.get(f"/v1/orgs/{org_id}/audit").status_code == audit
    assert member.patch(f"/v1/orgs/{org_id}", {"name": "renamed"}).status_code == update


def test_developer_cannot_escalate_own_role(
    org: tuple[User, str], user: Callable[..., User]
) -> None:
    admin, org_id = org
    dev = user()
    join(admin, org_id, dev, "developer")
    r = dev.patch(f"/v1/orgs/{org_id}/members/{dev.id}", {"role": "org_admin", "version": 1})
    assert r.status_code == 403


# --- invitations --------------------------------------------------------------------------------


def test_invitation_bound_to_verified_email(
    org: tuple[User, str], user: Callable[..., User]
) -> None:
    admin, org_id = org
    token = admin.post(
        f"/v1/orgs/{org_id}/invitations", {"email": "target@example.com", "role": "appsec"}
    ).json()["token"]
    other = user()
    assert other.post("/v1/invitations/accept", {"token": token}).status_code == 404
    unverified = user(email="target@example.com", email_verified=False)
    assert unverified.post("/v1/invitations/accept", {"token": token}).status_code == 404
    target = user(email="TARGET@example.com")
    assert target.post("/v1/invitations/accept", {"token": token}).status_code == 200
    # Single use.
    assert target.post("/v1/invitations/accept", {"token": token}).status_code == 404


def test_revoked_invitation_cannot_be_used(
    org: tuple[User, str], user: Callable[..., User]
) -> None:
    admin, org_id = org
    invitee = user()
    inv = admin.post(
        f"/v1/orgs/{org_id}/invitations", {"email": invitee.email, "role": "developer"}
    ).json()
    assert admin.delete(f"/v1/orgs/{org_id}/invitations/{inv['id']}").status_code == 204
    assert invitee.post("/v1/invitations/accept", {"token": inv["token"]}).status_code == 404
    listed = admin.get(f"/v1/orgs/{org_id}/invitations").json()
    assert listed[0]["status"] == "revoked" and "token" not in listed[0]


def test_expired_invitation_cannot_be_used(
    org: tuple[User, str], user: Callable[..., User], pg: dict[str, Engine]
) -> None:
    admin, org_id = org
    invitee = user()
    inv = admin.post(
        f"/v1/orgs/{org_id}/invitations", {"email": invitee.email, "role": "developer"}
    ).json()
    with pg["migrator"].begin() as c:
        c.execute(text("SELECT set_config('app.org_id', :o, true)"), {"o": org_id})
        c.execute(
            text("UPDATE invitation SET expires_at = now() - interval '1 second' WHERE id = :i"),
            {"i": inv["id"]},
        )
    assert invitee.post("/v1/invitations/accept", {"token": inv["token"]}).status_code == 404


# --- tenant isolation ---------------------------------------------------------------------------


def test_cross_tenant_access_is_indistinguishable_from_missing(
    org: tuple[User, str], user: Callable[..., User]
) -> None:
    admin_a, org_a = org
    admin_b = user()
    org_b = admin_b.post("/v1/orgs", {"name": "Org B"}).json()["id"]
    missing = str(uuid.uuid4())
    for path in ("", "/members", "/audit", "/invitations"):
        assert admin_a.get(f"/v1/orgs/{org_b}{path}").status_code == 404
        assert admin_a.get(f"/v1/orgs/{missing}{path}").status_code == 404
    assert admin_a.patch(f"/v1/orgs/{org_b}", {"name": "hijack"}).status_code == 404
    r = admin_a.post(
        f"/v1/orgs/{org_b}/invitations", {"email": "x@example.com", "role": "org_admin"}
    )
    assert r.status_code == 404
    # Using own org path with a user id from the other org does nothing.
    assert admin_a.delete(f"/v1/orgs/{org_a}/members/{admin_b.id}").status_code == 404
    assert admin_b.get(f"/v1/orgs/{org_b}").json()["name"] == "Org B"


def test_invitation_token_from_other_org_cannot_grant_access_elsewhere(
    org: tuple[User, str], user: Callable[..., User]
) -> None:
    admin_a, org_a = org
    admin_b = user()
    org_b = admin_b.post("/v1/orgs", {"name": "Org B2"}).json()["id"]
    dev = user()
    join(admin_a, org_a, dev, "developer")
    assert dev.get(f"/v1/orgs/{org_b}").status_code == 404
    assert [o["id"] for o in dev.get("/v1/me").json()["organizations"]] == [org_a]


def test_member_list_only_shows_own_org(org: tuple[User, str], user: Callable[..., User]) -> None:
    admin_a, org_a = org
    admin_b = user()
    admin_b.post("/v1/orgs", {"name": "Org B3"})
    emails = {m["email"] for m in admin_a.get(f"/v1/orgs/{org_a}/members").json()}
    assert emails == {admin_a.email}


# --- membership management ----------------------------------------------------------------------


def test_last_admin_cannot_be_demoted_or_removed(org: tuple[User, str]) -> None:
    admin, org_id = org
    r = admin.patch(f"/v1/orgs/{org_id}/members/{admin.id}", {"role": "developer", "version": 1})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "last_admin"
    assert admin.delete(f"/v1/orgs/{org_id}/members/{admin.id}").status_code == 409


def test_role_change_uses_optimistic_concurrency(
    org: tuple[User, str], user: Callable[..., User]
) -> None:
    admin, org_id = org
    m = user()
    join(admin, org_id, m, "developer")
    path = f"/v1/orgs/{org_id}/members/{m.id}"
    assert admin.patch(path, {"role": "appsec", "version": 1}).json()["role"] == "appsec"
    assert admin.patch(path, {"role": "auditor", "version": 1}).status_code == 409
    events = admin.get(f"/v1/orgs/{org_id}/audit").json()
    change = next(e for e in events if e["action"] == "member.role_change")
    assert change["detail"] == {"from": "developer", "to": "appsec"}


def test_removed_member_loses_access_immediately(
    org: tuple[User, str], user: Callable[..., User]
) -> None:
    admin, org_id = org
    m = user()
    join(admin, org_id, m, "appsec")
    assert m.get(f"/v1/orgs/{org_id}/members").status_code == 200
    assert admin.delete(f"/v1/orgs/{org_id}/members/{m.id}").status_code == 204
    assert m.get(f"/v1/orgs/{org_id}").status_code == 404
    assert m.get("/v1/me").json()["organizations"] == []
    revoked = admin.get(f"/v1/orgs/{org_id}/members", params={"include_revoked": True}).json()
    assert {x["email"]: x["status"] for x in revoked}[m.email] == "revoked"


def test_org_quota_per_user(user: Callable[..., User], app: FastAPI) -> None:
    u = user()
    for i in range(app.state.settings.max_orgs_per_user):
        assert u.post("/v1/orgs", {"name": f"Q{i}"}).status_code == 201
    r = u.post("/v1/orgs", {"name": "one too many"})
    assert r.status_code == 429


# --- database-level defence in depth ------------------------------------------------------------


def test_sessions_and_users_invisible_without_context(
    pg: dict[str, Engine], user: Callable[..., User]
) -> None:
    user()
    with pg["app"].connect() as c:
        for table in ("app_user", "user_session", "membership", "invitation", "oidc_login"):
            assert c.execute(text(f"SELECT count(*) FROM {table}")).scalar() == 0, table  # noqa: S608


def test_default_mfa_requirement_is_configurable(pg: dict[str, Engine], idp: FakeIdp) -> None:
    settings = Settings(
        public_url=ORIGIN,
        oidc_issuer=ISSUER,
        oidc_client_id=CLIENT_ID,
        oidc_client_secret=CLIENT_SECRET,
        default_mfa_required=False,
    )
    oidc = OidcClient(
        ISSUER,
        CLIENT_ID,
        CLIENT_SECRET,
        settings.redirect_uri,
        http=httpx2.Client(transport=idp.transport),
    )
    u = User(create_app(settings, engine=pg["app"], oidc=oidc), idp, mfa=False)
    org = u.post("/v1/orgs", {"name": "Local dev"}).json()
    assert org["mfa_required"] is False
    assert u.get(f"/v1/orgs/{org['id']}").status_code == 200


def test_login_and_logout_are_audited_in_member_orgs(
    org: tuple[User, str], user: Callable[..., User], app: FastAPI, idp: FakeIdp
) -> None:
    admin, org_id = org
    member = user()
    join(admin, org_id, member, "developer")
    outsider = user()
    assert member.post("/auth/logout").status_code == 204
    again = TestClient(app, base_url="http://127.0.0.1")
    assert idp.login(again, member.sub, member.email).status_code == 303
    events = admin.get(f"/v1/orgs/{org_id}/audit?limit=50").json()
    mine = [(e["action"], e["detail"]) for e in events if e["actor"] == str(member.id)]
    assert ("auth.logout", {}) in mine
    assert ("auth.login", {"amr": ["pwd", "otp"]}) in mine
    assert all(e["actor"] != str(outsider.id) for e in events)


def test_https_uses_host_prefixed_cookies(pg: dict[str, Engine], idp: FakeIdp) -> None:
    https = "https://acp.example.com"
    settings = Settings(
        public_url=https,
        allowed_hosts=["acp.example.com"],
        allowed_origins=[https],
        oidc_issuer=ISSUER,
        oidc_client_id=CLIENT_ID,
        oidc_client_secret=CLIENT_SECRET,
    )
    oidc = OidcClient(
        ISSUER,
        CLIENT_ID,
        CLIENT_SECRET,
        settings.redirect_uri,
        http=httpx2.Client(transport=idp.transport),
    )
    c = TestClient(create_app(settings, engine=pg["app"], oidc=oidc), base_url=https)
    r = idp.login(c, f"host-{uuid.uuid4().hex[:6]}", "host@example.com")
    cookies = r.headers.get_list("set-cookie")
    for name in ("__Host-acp_session=", "__Host-acp_csrf="):
        header = next(h for h in cookies if h.startswith(name))
        # Browsers only accept __Host- with Secure, Path=/ and no Domain.
        assert "Secure" in header and "Path=/" in header and "Domain" not in header
    assert not any(h.startswith("acp_session=") for h in cookies)
    me = c.get("/v1/me")
    assert me.status_code == 200
    # The unprefixed name is no longer honoured over HTTPS.
    raw = c.cookies.get("__Host-acp_session")
    plain = TestClient(c.app, base_url=https)
    plain.cookies.set("acp_session", raw)
    assert plain.get("/v1/me").status_code == 401
    csrf = c.cookies.get("__Host-acp_csrf", "")
    out = c.post("/auth/logout", headers={"Origin": https, "X-CSRF-Token": csrf})
    assert out.status_code == 204, out.text
    cleared = out.headers.get_list("set-cookie")
    assert any(h.startswith("__Host-acp_session=") and "Secure" in h for h in cleared)
