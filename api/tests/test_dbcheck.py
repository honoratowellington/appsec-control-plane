"""acp.dbcheck (restore verification, SEC-05): manifest diff, invariants and the CLI."""

import json
from typing import Any

import pytest
from sqlalchemy import Engine, text

from acp import dbcheck


def manifest(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "schema_version": "0006",
        "tables": {"system": {"rows": 2, "hash": "a"}, "asset": {"rows": 1, "hash": "b"}},
        "policies": ["p1"],
        "triggers": ["audit_event.no_update"],
        "security_definer_functions": ["f1"],
    }
    base.update(over)
    return base


def test_identical_manifests_have_no_problems() -> None:
    assert dbcheck.diff(manifest(), manifest()) == []


def test_diff_names_every_kind_of_drift() -> None:
    actual = manifest(
        schema_version="0005",
        tables={"system": {"rows": 1, "hash": "x"}, "extra": {"rows": 0, "hash": ""}},
        policies=[],
        triggers=[],
        security_definer_functions=["f1", "f2"],
    )
    problems = dbcheck.diff(manifest(), actual)
    assert "schema version 0005 != 0006" in problems
    assert "table asset missing" in problems
    assert any(p.startswith("table system: 1 rows, expected 2") for p in problems)
    assert "unexpected table extra" in problems
    assert {"policies differ", "triggers differ", "security_definer_functions differ"} <= set(
        problems
    )


def url(engine: Engine) -> str:
    return engine.url.render_as_string(hide_password=False)


@pytest.mark.db
def test_migrated_database_meets_invariants(pg: dict[str, Engine]) -> None:
    with pg["migrator"].connect() as c:
        assert dbcheck.invariants(c) == []


@pytest.mark.db
def test_invariants_catch_a_table_without_forced_rls(pg: dict[str, Engine]) -> None:
    with pg["migrator"].connect() as c, c.begin() as tx:
        c.execute(text("CREATE TABLE dbcheck_probe (id int)"))
        assert "RLS not forced on dbcheck_probe" in dbcheck.invariants(c)
        tx.rollback()


@pytest.mark.db
def test_cli_manifest_then_verify(
    pg: dict[str, Engine], tmp_path: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    assert dbcheck.main(["manifest", "--url", url(pg["migrator"])]) == 0
    path = tmp_path / "manifest.json"
    path.write_text(capsys.readouterr().out)
    code = dbcheck.main(
        [
            "verify",
            "--url",
            url(pg["migrator"]),
            "--manifest",
            str(path),
            "--app-url",
            url(pg["app"]),
        ]
    )
    report = json.loads(capsys.readouterr().out)
    assert code == 0, report
    assert report["ok"] is True and report["problems"] == []

    stale = json.loads(path.read_text())
    stale["schema_version"] = "0000"
    path.write_text(json.dumps(stale))
    assert dbcheck.main(["verify", "--url", url(pg["migrator"]), "--manifest", str(path)]) == 1
    assert "schema version" in capsys.readouterr().out
