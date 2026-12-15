"""Dead login states and sessions are purged; live ones and RLS boundaries are untouched."""

import uuid

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.exc import ProgrammingError
from test_identity import app, idp  # noqa: F401 - fixtures

from acp.db import scoped_session
from acp.tokens import digest

pytestmark = pytest.mark.db


def _login_row(engine: Engine, minutes: int, consumed: bool = False) -> str:
    h = digest(uuid.uuid4().hex)
    with scoped_session(engine, login_state_hash=h) as s:
        s.execute(
            text(
                "INSERT INTO oidc_login (state_hash, nonce, code_verifier, next_path, expires_at,"
                " consumed_at) VALUES (:h, 'n', 'v', '/', now() + make_interval(mins => :m),"
                " CASE WHEN :c THEN now() END)"
            ),
            {"h": h, "m": minutes, "c": consumed},
        )
    return h


def _login_exists(engine: Engine, h: str) -> bool:
    with scoped_session(engine, login_state_hash=h) as s:
        found = s.execute(text("SELECT 1 FROM oidc_login WHERE state_hash = :h"), {"h": h})
        return found.scalar_one_or_none() is not None


def test_login_purges_dead_states_and_keeps_live_ones(
    app: FastAPI,  # noqa: F811
    pg: dict[str, Engine],
) -> None:
    engine = pg["app"]
    expired = [_login_row(engine, -5) for _ in range(3)]
    consumed = _login_row(engine, 5, consumed=True)
    live = _login_row(engine, 5)
    r = TestClient(app, base_url="http://127.0.0.1").get("/auth/login", follow_redirects=False)
    assert r.status_code == 303
    assert not any(_login_exists(engine, h) for h in [*expired, consumed])
    assert _login_exists(engine, live)


def test_purge_removes_only_long_dead_sessions(pg: dict[str, Engine]) -> None:
    engine = pg["app"]
    user_id = uuid.uuid4()
    hashes = {name: digest(uuid.uuid4().hex) for name in ("old", "recent", "live")}
    with scoped_session(engine, oidc_iss="purge-test", oidc_sub=str(user_id)) as s:
        s.execute(text("SELECT set_config('app.user_id', :u, true)"), {"u": str(user_id)})
        s.execute(
            text(
                "INSERT INTO app_user (id, issuer, subject, email, email_verified, display_name)"
                " VALUES (:u, 'purge-test', :u, 'p@example.com', true, 'P')"
            ),
            {"u": user_id},
        )
        for name, hours, revoked in (("old", -48, False), ("recent", 1, True), ("live", 1, False)):
            s.execute(
                text(
                    "INSERT INTO user_session (token_hash, csrf_hash, user_id, expires_at,"
                    " revoked_at) VALUES (:h, 'c', :u, now() + make_interval(hours => :e),"
                    " CASE WHEN :r THEN now() END)"
                ),
                {"h": hashes[name], "u": user_id, "e": hours, "r": revoked},
            )
    with scoped_session(engine) as s:
        s.execute(text("SELECT acp_purge_expired_auth(1000)"))
    with scoped_session(engine, user_id=user_id) as s:
        left = set(s.execute(text("SELECT token_hash FROM user_session")).scalars())
    assert left == {hashes["recent"], hashes["live"]}


def test_runtime_role_still_cannot_delete_directly(pg: dict[str, Engine]) -> None:
    with pytest.raises(ProgrammingError, match="permission denied"):
        with scoped_session(pg["app"]) as s:
            s.execute(text("DELETE FROM oidc_login"))
