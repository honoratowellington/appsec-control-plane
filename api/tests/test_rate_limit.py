"""Rate limiting: tight on unauthenticated entry points, generous elsewhere, per client."""

from fastapi.testclient import TestClient

from acp.config import Settings
from acp.main import create_app
from acp.rate_limit import RateLimitMiddleware


def client(**kw: int) -> TestClient:
    # No database here: routes behind the limiter may fail with 500; only 429 matters.
    return TestClient(
        create_app(Settings(**kw)), base_url="http://127.0.0.1", raise_server_exceptions=False
    )


def test_auth_bucket_returns_429_with_retry_after_and_headers() -> None:
    c = client(rate_limit_auth_per_minute=2, rate_limit_api_per_minute=100)
    codes = [c.get("/auth/callback", params={"state": "x"}).status_code for _ in range(3)]
    assert 429 not in codes[:2] and codes[2] == 429
    r = c.get("/auth/login")
    assert r.status_code == 429
    assert r.json() == {"detail": {"code": "rate_limited"}}
    assert 1 <= int(r.headers["retry-after"]) <= 60
    assert r.headers["x-content-type-options"] == "nosniff"  # security headers still applied


def test_api_bucket_is_separate_and_health_is_never_limited() -> None:
    c = client(rate_limit_auth_per_minute=1, rate_limit_api_per_minute=3)
    for _ in range(5):
        assert c.get("/health").status_code == 200
    assert [c.get("/v1/meta").status_code for _ in range(4)] == [200, 200, 200, 429]


def test_disabled_with_zero() -> None:
    c = client(rate_limit_auth_per_minute=0)
    assert all(c.get("/v1/meta").status_code == 200 for _ in range(50))


async def _noop(scope: object, receive: object, send: object) -> None:
    return None


def test_window_resets_and_clients_are_independent() -> None:
    now = [0.0]
    rl = RateLimitMiddleware(_noop, auth_per_minute=1, api_per_minute=1, clock=lambda: now[0])
    assert rl._hit(("1.1.1.1", "auth")) is None
    assert rl._hit(("2.2.2.2", "auth")) is None  # another client
    assert rl._hit(("1.1.1.1", "api")) is None  # another bucket
    wait = rl._hit(("1.1.1.1", "auth"))
    assert wait is not None and 0 < wait <= 60
    now[0] = 60.0
    assert rl._hit(("1.1.1.1", "auth")) is None
