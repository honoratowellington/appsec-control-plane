"""PostgreSQL fixtures. DB tests run only when ACP_TEST_ADMIN_URL points at a disposable server.

ACP_TEST_ADMIN_URL: superuser URL (e.g. postgresql+psycopg://postgres@127.0.0.1:5432/postgres).
A fresh database `acp_test` is created, the dev roles script and migrations are applied.
"""

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine, create_engine, make_url, text

ROOT = Path(__file__).resolve().parents[2]
ADMIN_URL = os.environ.get("ACP_TEST_ADMIN_URL")


def _roles_sql() -> list[str]:
    sql = (ROOT / "db/init/01-roles.sql").read_text().replace("DATABASE acp", "DATABASE acp_test")
    head, _, tail = sql.partition("\\connect acp")
    return [head, tail]


@pytest.fixture(scope="session")
def pg() -> Iterator[dict[str, Engine]]:
    if not ADMIN_URL:
        pytest.skip("ACP_TEST_ADMIN_URL not set")
    admin = create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text("DROP DATABASE IF EXISTS acp_test WITH (FORCE)"))
        c.execute(text("DROP ROLE IF EXISTS acp_app"))
        c.execute(text("DROP ROLE IF EXISTS acp_migrator"))
        c.execute(text("CREATE DATABASE acp_test"))
    before, after = _roles_sql()
    with admin.connect() as c:
        c.exec_driver_sql(before)
    test_admin = create_engine(
        make_url(ADMIN_URL).set(database="acp_test"), isolation_level="AUTOCOMMIT"
    )
    with test_admin.connect() as c:
        c.exec_driver_sql(after)
    base = make_url(ADMIN_URL).set(database="acp_test")
    migrator_url = base.set(username="acp_migrator", password="acp_migrator_dev")
    app_url = base.set(username="acp_app", password="acp_app_dev")
    env = {**os.environ, "ACP_MIGRATION_DATABASE_URL": migrator_url.render_as_string(False)}
    subprocess.run(  # noqa: S603 - fixed argv, test-only
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=ROOT / "api",
        env=env,
        check=True,
    )
    engines = {"app": create_engine(app_url), "migrator": create_engine(migrator_url)}
    yield engines
    for e in engines.values():
        e.dispose()
    test_admin.dispose()
    admin.dispose()
