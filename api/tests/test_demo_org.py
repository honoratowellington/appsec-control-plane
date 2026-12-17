"""Demonstration organization (acp.cli demo create): complete, fictitious, replaceable."""

from collections.abc import Callable

import pytest
from sqlalchemy import Engine, text
from test_identity import User, app, idp, org, user  # noqa: F401

from acp import cli, demo_seed

pytestmark = pytest.mark.db


@pytest.fixture()
def run(pg: dict[str, Engine], monkeypatch: pytest.MonkeyPatch) -> Callable[..., int]:
    monkeypatch.setenv(
        "ACP_MIGRATION_DATABASE_URL", pg["migrator"].url.render_as_string(hide_password=False)
    )
    return lambda *argv: cli.main(list(argv))


def demo_org(u: User) -> str:
    orgs = [o for o in u.get("/v1/me").json()["organizations"] if o["demo"]]
    assert len(orgs) == 1, orgs
    return str(orgs[0]["id"])


def test_every_screen_has_something(user: Callable[..., User], run: Callable[..., int]) -> None:
    presenter = user()
    name = f"Demonstração {presenter.sub}"
    assert run("demo", "create", "--admin-email", presenter.email, "--name", name) == 0
    org_id = demo_org(presenter)
    base = f"/v1/orgs/{org_id}"
    o = presenter.get(base).json()
    assert o["demo"] is True and o["role"] == "org_admin" and o["name"] == name

    members = presenter.get(f"{base}/members").json()
    assert len(members) == 1 + len(demo_seed.PEOPLE)
    assert len(presenter.get(f"{base}/systems").json()) == len(demo_seed.SYSTEMS)

    page = presenter.get(f"{base}/findings", params={"status": "open"}).json()
    assert page["total"] >= 8
    everything = presenter.get(f"{base}/findings", params={"status": "all", "limit": 200}).json()
    assert everything["total"] == len(demo_seed.FINDINGS)
    statuses = {f["status"] for f in everything["items"]}
    assert statuses == {"open", "fixed", "accepted_risk", "false_positive"}

    m = presenter.get(f"{base}/findings/metrics").json()
    assert m["open"] >= 8 and m["overdue"] >= 2 and m["fixed_in_period"] >= 10
    assert any(s["mean_days_to_fix"] for s in m["by_severity"])
    assert len(m["trend"]) >= 12 and sum(p["new"] for p in m["trend"]) >= 10
    assert any(p["fixed"] for p in m["trend"])

    checks = presenter.get(f"{base}/code/gate-checks").json()
    assert {c["decision"] for c in checks} == {"pass", "block"}
    repos = presenter.get(f"{base}/code/repositories").json()
    assert len(repos) == 2
    assert presenter.get(f"{base}/code/scans").json()
    pol = presenter.get(f"{base}/policies/org/org").json()
    assert pol["version"] == 2 and {r["mode"] for r in pol["rules"]} == {"monitor", "enforce"}

    audit = {e["action"] for e in presenter.get(f"{base}/audit").json()}
    assert {"code.scan_ingest", "demo.load"} <= audit

    # A finding with its whole history: detected, fixed, reopened.
    [reopened] = presenter.get(f"{base}/findings", params={"q": "pickle"}).json()["items"]
    detail = presenter.get(f"{base}/findings/{reopened['id']}").json()
    assert [e["kind"] for e in detail["events"]] == ["detected", "fixed", "reopened"]


def test_replace_keeps_the_presenter_and_only_touches_demos(
    org: tuple[User, str], run: Callable[..., int], pg: dict[str, Engine]
) -> None:
    admin, real_org = org
    name = f"Demonstração {admin.sub}"
    assert run("demo", "create", "--admin-email", admin.email, "--name", name) == 0
    first = demo_org(admin)
    # Without --replace a second one is refused.
    assert run("demo", "create", "--admin-email", admin.email, "--name", name) == 2
    assert run("demo", "create", "--admin-email", admin.email, "--name", name, "--replace") == 0
    second = demo_org(admin)
    assert second != first
    assert admin.get(f"/v1/orgs/{first}").status_code == 404
    # The presenter and their real organization are untouched.
    assert admin.get(f"/v1/orgs/{real_org}/systems").status_code == 200
    with pg["migrator"].connect() as c:
        fakes = c.execute(
            text("SELECT count(*) FROM app_user WHERE issuer = :i"), {"i": demo_seed.ISSUER}
        ).scalar_one()
    # The fictitious people of the replaced demonstration went with it.
    assert fakes % len(demo_seed.PEOPLE) == 0
    # A demonstration is deleted without an ended contract or an export, presenter kept.
    assert (
        run(
            "org",
            "delete",
            "--org-id",
            second,
            "--confirm-name",
            name,
            "--reason",
            "Fim da apresentação",
            "--yes",
        )
        == 0
    )
    assert admin.get("/v1/me").status_code == 200
    assert admin.get(f"/v1/orgs/{second}").status_code == 404


def test_unknown_presenter(run: Callable[..., int]) -> None:
    assert run("demo", "create", "--admin-email", "ninguem@example.com") == 2


def test_customers_cannot_mark_or_unmark_demos(
    org: tuple[User, str], pg: dict[str, Engine]
) -> None:
    _, org_id = org
    with pg["app"].connect() as c:
        c.execute(text("SELECT set_config('app.org_id', :o, false)"), {"o": org_id})
        with pytest.raises(Exception, match="only the operator"):
            c.execute(text("UPDATE organization SET demo = true WHERE id = :o"), {"o": org_id})
        c.rollback()
