"""A write is committed before the client sees success (no 2xx for a failed commit)."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from test_identity import User, app, idp, org, user  # noqa: F401 - fixtures

import acp.deps

pytestmark = pytest.mark.db


def test_failed_commit_is_not_reported_as_success(
    org: tuple[User, str],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    admin, org_id = org
    real = acp.deps.scoped_session

    @contextmanager
    def failing_on_exit(engine: Any, **values: Any) -> Iterator[Session]:
        with real(engine, **values) as s:
            yield s
            if "org_id" in values:
                raise RuntimeError("simulated commit failure")

    monkeypatch.setattr(acp.deps, "scoped_session", failing_on_exit)
    admin.c = TestClient(
        admin.c.app,
        base_url="http://127.0.0.1",
        cookies=admin.c.cookies,
        raise_server_exceptions=False,
    )
    r = admin.post(f"/v1/orgs/{org_id}/systems", {"name": "Never committed"})
    assert r.status_code == 500
    monkeypatch.setattr(acp.deps, "scoped_session", real)
    names = [s["name"] for s in admin.get(f"/v1/orgs/{org_id}/systems").json()]
    assert "Never committed" not in names
