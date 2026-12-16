"""PostgreSQL fixtures. DB tests run only when ACP_TEST_ADMIN_URL points at a disposable server.

ACP_TEST_ADMIN_URL: superuser URL (e.g. postgresql+psycopg://postgres@127.0.0.1:5432/postgres).
A fresh database `acp_test` is created, the dev roles script and migrations are applied.
"""

import os
from collections.abc import Iterator

import pytest
from pgsetup import prepare_database
from sqlalchemy import Engine, create_engine

ADMIN_URL = os.environ.get("ACP_TEST_ADMIN_URL")
# Every TestClient shares one client address; the limiter has its own tests (test_rate_limit).
os.environ.setdefault("ACP_RATE_LIMIT_AUTH_PER_MINUTE", "0")


@pytest.fixture(scope="session")
def pg() -> Iterator[dict[str, Engine]]:
    if not ADMIN_URL:
        pytest.skip("ACP_TEST_ADMIN_URL not set")
    urls = prepare_database(ADMIN_URL)
    app_url, migrator_url = urls["app"], urls["migrator"]
    engines = {"app": create_engine(app_url), "migrator": create_engine(migrator_url)}
    yield engines
    for e in engines.values():
        e.dispose()
