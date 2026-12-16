"""Incident containment through the operator CLI (SEC-06, SEC-08)."""

from collections.abc import Callable

import pytest
from fake_idp import FakeIdp
from sqlalchemy import Engine, text
from test_identity import User, app, idp, join, org, user  # noqa: F401

from acp import cli

pytestmark = pytest.mark.db


@pytest.fixture()
def run(pg: dict[str, Engine], monkeypatch: pytest.MonkeyPatch) -> Callable[..., int]:
    monkeypatch.setenv(
        "ACP_MIGRATION_DATABASE_URL", pg["migrator"].url.render_as_string(hide_password=False)
    )
    return lambda *argv: cli.main(list(argv))


def platform_events(pg: dict[str, Engine], target: str) -> list[str]:
    with pg["migrator"].connect() as c:
        return list(
            c.execute(
                text("SELECT action FROM platform_audit_event WHERE target = :t ORDER BY id"),
                {"t": target},
            ).scalars()
        )


def test_session_revoke_and_disable(
    org: tuple[User, str],
    idp: FakeIdp,
    run: Callable[..., int],
    pg: dict[str, Engine],
) -> None:
    admin, org_id = org
    assert admin.get(f"/v1/orgs/{org_id}/systems").status_code == 200

    # Revoke sessions only: the account stays enabled and can sign in again.
    assert (
        run(
            "sessions", "revoke", "--email", admin.email, "--reason", "Notebook perdido (exercício)"
        )
        == 0
    )
    assert admin.get("/v1/me").status_code == 401
    assert idp.login(admin.c, admin.sub, admin.email).status_code == 303
    assert admin.get(f"/v1/orgs/{org_id}/systems").status_code == 200

    # Disable: sessions die at once and a new login is refused.
    assert (
        run("user", "disable", "--email", admin.email, "--reason", "Conta comprometida (exercício)")
        == 0
    )
    assert admin.get("/v1/me").status_code == 401
    assert idp.login(admin.c, admin.sub, admin.email).status_code == 403

    # Re-enable: login works again; old sessions stay revoked.
    assert (
        run("user", "enable", "--email", admin.email, "--reason", "Credenciais trocadas no IdP")
        == 0
    )
    assert admin.get("/v1/me").status_code == 401
    assert idp.login(admin.c, admin.sub, admin.email).status_code == 303
    assert admin.get(f"/v1/orgs/{org_id}/systems").status_code == 200

    assert platform_events(pg, f"user:{admin.id}") == [
        "sessions.revoke",
        "user.disable",
        "user.enable",
    ]


def test_cli_requires_a_reason(run: Callable[..., int]) -> None:
    with pytest.raises(SystemExit) as e:
        run("user", "disable", "--email", "x@example.com", "--reason", "curto")
    assert e.value.code == 2


def test_runtime_role_cannot_disable_or_revoke_others(
    org: tuple[User, str],
    user: Callable[..., User],
    pg: dict[str, Engine],
) -> None:
    admin, _ = org
    other = user()
    with pg["app"].begin() as c:
        assert c.execute(text("UPDATE app_user SET disabled_at = now()")).rowcount == 0
        assert c.execute(text("UPDATE user_session SET revoked_at = now()")).rowcount == 0
    assert other.get("/v1/me").status_code == 200
    assert admin.get("/v1/me").status_code == 200
