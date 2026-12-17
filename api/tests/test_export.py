"""Organization export (LGPD, closing a customer) and credentials kept out of logs (SEC-02)."""

import logging
from collections.abc import Callable
from typing import Any

import pytest
from fastapi import FastAPI
from test_code import enabled, ingest, report  # noqa: F401
from test_identity import User, app, idp, join, org, user  # noqa: F401
from test_inventory import mk_system
from test_platform import consultant, grant, grant_role  # noqa: F401

from acp.log_redaction import RedactingFilter, redact_path, redact_text

pytestmark = pytest.mark.db


def test_admin_exports_everything_without_credentials(
    app: FastAPI, enabled: tuple[User, str, dict[str, Any]], user: Callable[..., User]
) -> None:
    admin, org_id, repo = enabled
    token = repo["ingest_token"]
    mk_system(admin, org_id, "Loja")
    assert ingest(app, token, report("semgrep")).status_code == 201
    invite = admin.post(
        f"/v1/orgs/{org_id}/invitations", {"email": "novo@example.com", "role": "developer"}
    ).json()["token"]
    r = admin.get(f"/v1/orgs/{org_id}/export")
    assert r.status_code == 200, r.text
    assert r.headers["content-disposition"].startswith("attachment; filename=")
    assert r.headers["cache-control"] == "no-store"
    body = r.json()
    assert body["format"] == "acp-org-export" and body["organization"]["id"] == org_id
    t = body["tables"]
    assert [m["email"] for m in t["members"]] == [admin.email]
    assert [s["name"] for s in t["systems"]] == ["Loja"]
    assert len(t["findings"]) == 2 and len(t["scans"]) == 1 and t["finding_events"]
    assert t["invitations"][0]["email"] == "novo@example.com"
    assert t["ingest_tokens"][0]["prefix"] == token[:12]
    # Never a credential or its hash.
    assert token not in r.text and invite not in r.text and "token_hash" not in r.text
    assert admin.c.cookies.get("acp_session", "") not in r.text
    # Exporting is itself audited, before the data is read.
    assert any(e["action"] == "org.export" for e in t["audit_events"])


def test_only_the_administrator_exports_and_only_their_organization(
    org: tuple[User, str], user: Callable[..., User], consultant: User
) -> None:
    admin, org_id = org
    for role in ("appsec", "auditor", "developer", "billing"):
        member = user()
        join(admin, org_id, member, role)
        assert member.get(f"/v1/orgs/{org_id}/export").status_code == 403, role
    g = grant(admin, org_id, consultant)
    assert g.status_code == 201
    assert consultant.get(f"/v1/orgs/{org_id}/export").status_code == 403
    # Leave no active grant behind: the Owner portfolio test counts them platform-wide.
    assert admin.delete(f"/v1/orgs/{org_id}/consultant-grants/{g.json()['id']}").status_code == 204
    other = user()
    other_org = other.post("/v1/orgs", {"name": "Outra"}).json()["id"]
    mk_system(other, other_org, "Segredo da outra")
    assert other.get(f"/v1/orgs/{org_id}/export").status_code == 404
    mine = admin.get(f"/v1/orgs/{org_id}/export").text
    assert "Segredo da outra" not in mine and other.email not in mine


# --- SEC-02: logs -----------------------------------------------------------------------------


def test_callback_code_and_tokens_are_redacted_from_access_logs() -> None:
    path = "/auth/callback?code=abc123&state=xyz&next=/systems"
    assert redact_path(path) == "/auth/callback?code=REDACTED&state=REDACTED&next=/systems"
    assert redact_path("/health") == "/health"
    assert "SECRETPART" not in redact_text("Bearer acp_ing_abcdSECRETPARTxxxxxxxx")
    record = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        __file__,
        1,
        '%s - "%s %s HTTP/%s" %d',
        ("127.0.0.1:1", "GET", path, "1.1", 303),
        None,
    )
    assert RedactingFilter().filter(record)
    assert "abc123" not in record.getMessage() and "REDACTED" in record.getMessage()


def test_no_credential_reaches_application_logs(
    app: FastAPI,
    enabled: tuple[User, str, dict[str, Any]],
    user: Callable[..., User],
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    admin, org_id, repo = enabled
    token = repo["ingest_token"]
    member = user()
    join(admin, org_id, member, "developer")
    assert ingest(app, token, report("gitleaks")).status_code == 201
    assert ingest(app, token + "x", report("gitleaks")).status_code == 401
    logging.getLogger("acp.auth").warning("token seen: %s", token)  # a careless future log
    text = caplog.text
    secrets = [token, admin.c.cookies.get("acp_session", ""), member.c.cookies.get("acp_csrf", "")]
    assert all(s and s not in text for s in secrets)
