"""Deleting an organization at the end of a contract (SEC-06): operator CLI only."""

import uuid
from collections.abc import Callable

import pytest
from fastapi import FastAPI
from sqlalchemy import Engine, text
from test_code import enable, ingest, repo_asset, report
from test_gate import gate
from test_identity import User, app, idp, join, org, user  # noqa: F401
from test_inventory import link, mk_system
from test_platform import grant, grant_role, owner  # noqa: F401

from acp import cli, org_purge

pytestmark = pytest.mark.db
REASON = "Fim do contrato da POC (teste)"


@pytest.fixture()
def run(pg: dict[str, Engine], monkeypatch: pytest.MonkeyPatch) -> Callable[..., int]:
    monkeypatch.setenv(
        "ACP_MIGRATION_DATABASE_URL", pg["migrator"].url.render_as_string(hide_password=False)
    )
    return lambda *argv: cli.main(list(argv))


def counts(pg: dict[str, Engine], org_id: str) -> dict[str, int]:
    with pg["migrator"].begin() as c:
        p = org_purge.plan(c, uuid.UUID(org_id))
        return p.rows if p else {}


def populate(
    app: FastAPI, admin: User, org_id: str, consultant: User, dev: User, owner: User
) -> None:
    """Something in every kind of table: inventory, code, gate, policy, people, export."""
    system = mk_system(admin, org_id, name="Loja", technical_owner_id=str(admin.id))
    assign = f"/v1/orgs/{org_id}/systems/{system['id']}/assignments/{dev.id}"
    assert admin.c.put(assign, headers=admin.headers()).status_code == 204
    r = owner.c.put(
        f"/v1/platform/customers/{org_id}/entitlements",
        json={"base_version": 0, "max_code_repositories": 2},
        headers=owner.headers(),
    )
    assert r.status_code == 200, r.text
    asset = repo_asset(admin, org_id)
    link(admin, org_id, system["id"], asset["id"])
    repo = enable(admin, org_id, asset["id"]).json()
    assert ingest(app, repo["ingest_token"], report("semgrep")).status_code == 201
    r = admin.c.put(
        f"/v1/orgs/{org_id}/policies/org/org",
        json={
            "base_version": 0,
            "rules": [
                {
                    "module": "sast",
                    "severities": ["CRITICAL", "HIGH"],
                    "branches": ["main"],
                    "mode": "enforce",
                }
            ],
            "comment": "Bloquear críticas",
        },
        headers=admin.headers(),
    )
    assert r.status_code == 200, r.text
    assert gate(app, repo["ingest_token"], report("semgrep"), branch="main").status_code == 200
    f = admin.get(f"/v1/orgs/{org_id}/findings").json()["items"][0]
    r = admin.post(
        f"/v1/orgs/{org_id}/findings/{f['id']}/triage",
        {"status": "accepted_risk", "reason": "Risco aceito pelo time", "version": 1},
    )
    assert r.status_code == 200, r.text
    r = admin.c.put(
        f"/v1/orgs/{org_id}/findings/sla",
        json={
            "version": 0,
            "days": {"critical": 5, "high": 20, "medium": 60, "low": None, "info": None},
        },
        headers=admin.headers(),
    )
    assert r.status_code == 200, r.text
    assert (
        admin.post(
            f"/v1/orgs/{org_id}/invitations", {"email": "pendente@example.com", "role": "developer"}
        ).status_code
        == 201
    )
    assert grant(admin, org_id, consultant).status_code == 201
    assert admin.get(f"/v1/orgs/{org_id}/export").status_code == 200


def end_contract(owner: User, org_id: str) -> None:
    r = owner.c.put(
        f"/v1/platform/customers/{org_id}/contract",
        json={"base_version": 0, "status": "ended", "plan": "POC"},
        headers=owner.headers(),
    )
    assert r.status_code == 200, r.text


def test_deletes_everything_of_one_org_and_nothing_else(
    app: FastAPI,
    org: tuple[User, str],
    user: Callable[..., User],
    owner: User,
    grant_role: Callable[..., None],
    run: Callable[..., int],
    pg: dict[str, Engine],
) -> None:
    admin, org_id = org
    consultant = user()
    grant_role(consultant, "consultant")
    only_here, also_elsewhere = user(), user()
    join(admin, org_id, only_here, "developer")
    join(admin, org_id, also_elsewhere, "appsec")
    other_id = also_elsewhere.post("/v1/orgs", {"name": "Outra empresa"}).json()["id"]
    populate(app, admin, org_id, consultant, only_here, owner)
    other_before = counts(pg, other_id)
    sso = ["--alias", "synthetic-saml", "--domains", "synthetic.example", "--reason", REASON]
    assert run("sso", "set", "--org-id", org_id, *sso) == 0

    before = counts(pg, org_id)
    # Every table with org_id holds something, so the test covers each one of them.
    empty = [t for t, n in before.items() if n == 0 and t not in ("customer_contract",)]
    assert empty == [], empty

    name = "Synthetic Org"
    # The contract is not ended yet: refused, nothing deleted.
    assert (
        run(
            "org", "delete", "--org-id", org_id, "--confirm-name", name, "--reason", REASON, "--yes"
        )
        == 2
    )
    end_contract(owner, org_id)
    # Wrong name: refused.
    assert (
        run(
            "org",
            "delete",
            "--org-id",
            org_id,
            "--confirm-name",
            "Synthetic",
            "--reason",
            REASON,
            "--yes",
        )
        == 2
    )
    # Dry run: shows, deletes nothing.
    assert run("org", "delete", "--org-id", org_id, "--confirm-name", name, "--reason", REASON) == 0
    assert counts(pg, org_id)["organization"] == 1

    assert (
        run(
            "org", "delete", "--org-id", org_id, "--confirm-name", name, "--reason", REASON, "--yes"
        )
        == 0
    )
    assert counts(pg, org_id) == {}
    with pg["migrator"].begin() as c:
        c.execute(text("SELECT set_config('app.purge_org', :o, true)"), {"o": org_id})
        for t in org_purge.tenant_tables(c):
            col = "id" if t == "organization" else "org_id"
            n = c.execute(text(f"SELECT count(*) FROM {t} WHERE {col} = :o"), {"o": org_id})
            assert n.scalar_one() == 0, t
        emails = set(
            c.execute(
                text("SELECT email FROM app_user WHERE id = ANY(:ids)"),
                {"ids": [admin.id, only_here.id, also_elsewhere.id, consultant.id]},
            ).scalars()
        )
        detail = c.execute(
            text(
                "SELECT detail FROM platform_audit_event WHERE action = 'org.delete' "
                "AND target = :t"
            ),
            {"t": f"org:{org_id}"},
        ).scalar_one()
    # Accounts only here are gone; the one in another org and the consultant stay.
    assert emails == {also_elsewhere.email, consultant.email}
    assert detail["name"] == name and detail["users_deleted"] == 2
    assert detail["rows"]["finding"] >= 1 and detail["reason"] == REASON
    assert admin.get("/v1/me").status_code == 401
    assert also_elsewhere.get(f"/v1/orgs/{org_id}/systems").status_code == 404
    assert also_elsewhere.get(f"/v1/orgs/{other_id}/systems").status_code == 200
    assert counts(pg, other_id) == other_before
    assert consultant.get("/v1/me").status_code == 200


def test_export_is_required_unless_declined(
    org: tuple[User, str], owner: User, run: Callable[..., int], pg: dict[str, Engine]
) -> None:
    _, org_id = org
    end_contract(owner, org_id)
    args = [
        "org",
        "delete",
        "--org-id",
        org_id,
        "--confirm-name",
        "Synthetic Org",
        "--reason",
        REASON,
        "--yes",
    ]
    assert run(*args) == 2
    assert counts(pg, org_id)["organization"] == 1
    assert run(*args, "--without-export") == 0
    assert counts(pg, org_id) == {}


def test_cli_validates_arguments(run: Callable[..., int]) -> None:
    with pytest.raises(SystemExit):
        run("org", "delete", "--org-id", "x", "--confirm-name", "y", "--reason", "curto")
    with pytest.raises(SystemExit):
        run("org", "delete", "--reason", REASON)
    assert run("org", "delete", "--org-id", "nope", "--confirm-name", "y", "--reason", REASON) == 2
    missing = "00000000-0000-0000-0000-000000000000"
    assert run("org", "delete", "--org-id", missing, "--confirm-name", "y", "--reason", REASON) == 2
    assert run("org", "list") == 0


def test_runtime_role_cannot_purge(org: tuple[User, str], pg: dict[str, Engine]) -> None:
    """acp_app setting the purge variable gains nothing: no grant, not the definer."""
    admin, org_id = org
    with pg["app"].connect() as c:
        c.execute(text("SELECT set_config('app.purge_org', :o, false)"), {"o": org_id})
        c.execute(text("SELECT set_config('app.org_id', :o, false)"), {"o": org_id})
        for t in ("audit_event", "organization", "membership"):
            with pytest.raises(Exception, match="permission denied"):
                c.execute(text(f"DELETE FROM {t}"))
            c.rollback()
    assert admin.get(f"/v1/orgs/{org_id}/systems").status_code == 200


def test_append_only_still_holds_for_the_migrator(
    org: tuple[User, str], pg: dict[str, Engine]
) -> None:
    """Without the purge variable, or for another organization, history cannot be deleted."""
    _, org_id = org
    with pg["migrator"].connect() as c:
        c.execute(text("SELECT set_config('app.org_id', :o, false)"), {"o": org_id})
        with pytest.raises(Exception, match="append-only"):
            c.execute(text("UPDATE audit_event SET action = 'x' WHERE org_id = :o"), {"o": org_id})
        c.rollback()
        other = "00000000-0000-0000-0000-000000000001"
        c.execute(text("SELECT set_config('app.purge_org', :o, false)"), {"o": other})
        c.execute(text("SELECT set_config('app.org_id', :o, false)"), {"o": org_id})
        # Purging another organization does not open this one's history.
        with pytest.raises(Exception, match="append-only"):
            c.execute(text("DELETE FROM audit_event WHERE org_id = :o"), {"o": org_id})
        c.rollback()
        with pytest.raises(Exception, match="append-only"):
            c.execute(text("DELETE FROM platform_audit_event"))
        c.rollback()
