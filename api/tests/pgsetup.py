"""Create a disposable `acp_test` database with dev roles and all migrations (tests, E2E)."""

import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import URL, create_engine, make_url, text

ROOT = Path(__file__).resolve().parents[2]


def _roles_sql() -> list[str]:
    sql = (ROOT / "db/init/01-roles.sql").read_text().replace("DATABASE acp", "DATABASE acp_test")
    head, _, tail = sql.partition("\\connect acp")
    return [head, tail]


def prepare_database(admin_url: str) -> dict[str, URL]:
    """Drop and recreate acp_test. Returns migrator and app URLs. Never point at a real server."""
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text("DROP DATABASE IF EXISTS acp_test WITH (FORCE)"))
        c.execute(text("DROP ROLE IF EXISTS acp_app"))
        c.execute(text("DROP ROLE IF EXISTS acp_migrator"))
        c.execute(text("CREATE DATABASE acp_test"))
    before, after = _roles_sql()
    with admin.connect() as c:
        c.exec_driver_sql(before)
    base = make_url(admin_url).set(database="acp_test")
    test_admin = create_engine(base, isolation_level="AUTOCOMMIT")
    with test_admin.connect() as c:
        c.exec_driver_sql(after)
    test_admin.dispose()
    admin.dispose()
    migrator_url = base.set(username="acp_migrator", password="acp_migrator_dev")
    app_url = base.set(username="acp_app", password="acp_app_dev")
    env = {**os.environ, "ACP_MIGRATION_DATABASE_URL": migrator_url.render_as_string(False)}
    subprocess.run(  # noqa: S603 - fixed argv, test-only
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=ROOT / "api",
        env=env,
        check=True,
    )
    return {"migrator": migrator_url, "app": app_url}
