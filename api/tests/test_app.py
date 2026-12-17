from fastapi.testclient import TestClient

from acp.config import Settings
from acp.main import create_app


def client(environment: str = "development") -> TestClient:
    return TestClient(create_app(Settings(environment=environment)), base_url="http://127.0.0.1")


def test_health() -> None:
    r = client().get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_security_headers_present() -> None:
    r = client().get("/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert r.headers["cache-control"] == "no-store"


def test_hsts_only_when_served_over_https() -> None:
    assert "strict-transport-security" not in client().get("/health").headers
    https = TestClient(
        create_app(Settings(public_url="https://app.example")), base_url="http://127.0.0.1"
    )
    hsts = https.get("/health").headers["strict-transport-security"]
    assert "max-age=31536000" in hsts
    assert "includeSubDomains" in hsts


def test_untrusted_host_rejected() -> None:
    r = client().get("/health", headers={"Host": "evil.example"})
    assert r.status_code == 400


def test_meta_reports_no_external_capability_and_no_merge_authority() -> None:
    body = client().get("/v1/meta").json()
    assert body["merge_authorization"] == "disabled"
    states = {c["id"]: c["state"] for c in body["capabilities"]}
    # Only SARIF import and the merge gate in the customer's CI exist (ADR-0021, ADR-0022).
    assert states.pop("scanners") == "not_connected"
    assert states.pop("policy.enforcement") == "not_connected"
    assert states and all(s == "not_available" for s in states.values())


def test_api_docs_disabled_outside_development() -> None:
    assert client("production").get("/docs").status_code == 404
    assert client("production").get("/openapi.json").status_code == 404
