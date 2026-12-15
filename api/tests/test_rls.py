"""Cross-tenant negative tests against real PostgreSQL (ADR-0005, SEC-01)."""

import uuid

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError, ProgrammingError

from acp.db import tenant_session

pytestmark = pytest.mark.db


@pytest.fixture()
def two_orgs(pg: dict[str, Engine]) -> tuple[uuid.UUID, uuid.UUID]:
    a, b = uuid.uuid4(), uuid.uuid4()
    for org, name in ((a, "Synthetic Org A"), (b, "Synthetic Org B")):
        with tenant_session(pg["app"], org) as s:
            s.execute(
                text("INSERT INTO organization (id, name) VALUES (:i, :n)"), {"i": org, "n": name}
            )
            s.execute(
                text(
                    "INSERT INTO audit_event (org_id, actor, action) "
                    "VALUES (:o, 'test', 'org.create')"
                ),
                {"o": org},
            )
    return a, b


def test_app_role_cannot_bypass_rls(pg: dict[str, Engine]) -> None:
    with pg["app"].connect() as c:
        row = c.execute(
            text("SELECT rolbypassrls, rolsuper FROM pg_roles WHERE rolname = current_user")
        ).one()
    assert row == (False, False)


def test_no_tenant_bound_sees_nothing(pg: dict[str, Engine], two_orgs: object) -> None:
    with pg["app"].connect() as c:
        assert c.execute(text("SELECT count(*) FROM organization")).scalar() == 0
        assert c.execute(text("SELECT count(*) FROM audit_event")).scalar() == 0


def test_tenant_reads_only_its_rows(
    pg: dict[str, Engine], two_orgs: tuple[uuid.UUID, uuid.UUID]
) -> None:
    a, b = two_orgs
    with tenant_session(pg["app"], a) as s:
        orgs = s.execute(text("SELECT id FROM organization")).scalars().all()
        assert orgs == [a]
        events = s.execute(text("SELECT DISTINCT org_id FROM audit_event")).scalars().all()
        assert events == [a]


def test_tenant_cannot_write_into_other_tenant(
    pg: dict[str, Engine], two_orgs: tuple[uuid.UUID, uuid.UUID]
) -> None:
    a, b = two_orgs
    with pytest.raises(ProgrammingError, match="row-level security"):
        with tenant_session(pg["app"], a) as s:
            s.execute(
                text("INSERT INTO audit_event (org_id, actor, action) VALUES (:o, 'x', 'forged')"),
                {"o": b},
            )


def test_tenant_cannot_update_other_tenant(
    pg: dict[str, Engine], two_orgs: tuple[uuid.UUID, uuid.UUID]
) -> None:
    a, b = two_orgs
    with tenant_session(pg["app"], a) as s:
        result = s.execute(text("UPDATE organization SET name = 'hijack' WHERE id = :b"), {"b": b})
        assert result.rowcount == 0


def test_audit_is_append_only(pg: dict[str, Engine], two_orgs: tuple[uuid.UUID, uuid.UUID]) -> None:
    a, _ = two_orgs
    with pytest.raises(DBAPIError, match="permission denied"):
        with tenant_session(pg["app"], a) as s:
            s.execute(text("UPDATE audit_event SET action = 'tampered'"))
    with pytest.raises(DBAPIError, match="permission denied"):
        with tenant_session(pg["app"], a) as s:
            s.execute(text("DELETE FROM audit_event"))
    # Even the schema owner is blocked by the trigger.
    with pytest.raises(DBAPIError, match="append-only"):
        with pg["migrator"].begin() as c:
            c.execute(text("SELECT set_config('app.org_id', :o, true)"), {"o": str(a)})
            c.execute(text("DELETE FROM audit_event"))


def test_org_id_must_be_uuid(pg: dict[str, Engine]) -> None:
    with pytest.raises(TypeError):
        with tenant_session(pg["app"], "not-a-uuid"):  # type: ignore[arg-type]
            pass
