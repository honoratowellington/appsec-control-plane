"""Backup and restore into a separate database keep data, RLS and isolation (SEC-05).

Uses pg_dump/pg_restore from PATH (same major version as the server). Without them the test is
skipped, unless ACP_REQUIRE_PG_TOOLS=1 (set in CI) makes it fail instead.
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from conftest import ADMIN_URL
from sqlalchemy import create_engine, make_url, text
from test_identity import User, app, idp, org, user  # noqa: F401

from acp import dbcheck

pytestmark = pytest.mark.db
TARGET = "acp_restore_test"


def _unusable(reason: str) -> None:
    if os.environ.get("ACP_REQUIRE_PG_TOOLS") == "1":
        pytest.fail(reason)
    pytest.skip(reason)


def _tools(server_major: int) -> tuple[str, str]:
    dump, restore = shutil.which("pg_dump"), shutil.which("pg_restore")
    if not dump or not restore:
        _unusable("pg_dump/pg_restore not installed")
    assert dump and restore
    out = subprocess.run([restore, "--version"], capture_output=True, text=True, check=True)  # noqa: S603
    major = int(re.search(r"(\d+)\.", out.stdout).group(1))  # type: ignore[union-attr]
    # A newer pg_dump writes settings an older server rejects (e.g. transaction_timeout on 16).
    if major != server_major:
        _unusable(
            f"pg_restore {major} does not match server {server_major}; use the server's tools"
        )
    return dump, restore


def test_restore_into_separate_database(org: tuple[User, str], tmp_path: Path) -> None:
    admin, org_id = org
    sys_id = admin.post(f"/v1/orgs/{org_id}/systems", {"name": "Restore drill"}).json()["id"]
    assert ADMIN_URL
    base = make_url(ADMIN_URL).set(drivername="postgresql")
    src = base.set(database="acp_test").render_as_string(hide_password=False)
    dst = base.set(database=TARGET)
    sa_admin = create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    with sa_admin.connect() as c:
        server_major = int(c.execute(text("SHOW server_version_num")).scalar_one()) // 10000
    dump_bin, restore_bin = _tools(server_major)
    dump_file = tmp_path / "acp.dump"
    subprocess.run([dump_bin, "-Fc", "-f", str(dump_file), "-d", src], check=True)  # noqa: S603
    with sa_admin.connect() as c:
        c.execute(text(f"DROP DATABASE IF EXISTS {TARGET} WITH (FORCE)"))
        c.execute(text(f"CREATE DATABASE {TARGET} OWNER acp_migrator"))
        c.execute(text(f"GRANT CONNECT ON DATABASE {TARGET} TO acp_app"))
    try:
        subprocess.run(  # noqa: S603
            [
                restore_bin,
                "--exit-on-error",
                "-d",
                dst.render_as_string(hide_password=False),
                str(dump_file),
            ],
            check=True,
        )
        source_admin = create_engine(make_url(ADMIN_URL).set(database="acp_test"))
        target_admin = create_engine(make_url(ADMIN_URL).set(database=TARGET))
        with source_admin.connect() as s, target_admin.connect() as t:
            expected = dbcheck.manifest(s)
            actual = dbcheck.manifest(t)
            assert dbcheck.diff(expected, actual) == []
            assert dbcheck.invariants(t) == []
            assert actual["tables"]["system"]["rows"] >= 1
        app_url = make_url(ADMIN_URL).set(
            database=TARGET, username="acp_app", password="acp_app_dev"
        )
        assert dbcheck.app_probe(app_url.render_as_string(hide_password=False)) == []
        # The restored copy still isolates tenants: org context sees its own system only.
        with create_engine(app_url).begin() as c:
            c.execute(text("SELECT set_config('app.org_id', :o, true)"), {"o": org_id})
            names = set(c.execute(text("SELECT id::text FROM system")).scalars())
            assert sys_id in names
            other = c.execute(
                text("SELECT count(*) FROM system WHERE org_id <> CAST(:o AS uuid)"), {"o": org_id}
            ).scalar_one()
            assert other == 0
        # A tampered copy is caught.
        with target_admin.begin() as c:
            c.execute(text("ALTER TABLE system NO FORCE ROW LEVEL SECURITY"))
        with target_admin.connect() as t:
            assert "RLS not forced on system" in dbcheck.invariants(t)
        source_admin.dispose()
        target_admin.dispose()
    finally:
        with sa_admin.connect() as c:
            c.execute(text(f"DROP DATABASE IF EXISTS {TARGET} WITH (FORCE)"))
        sa_admin.dispose()
