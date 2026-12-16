"""Browser E2E harness: the real API plus an in-process fake IdP. TEST ONLY, never deploy.

Run only against a disposable PostgreSQL (it drops and recreates `acp_test`):

    ACP_E2E=1 ACP_TEST_ADMIN_URL=postgresql+psycopg://postgres@127.0.0.1:5432/postgres \\
        python tests/e2e_server.py

The fake IdP signs real RS256 tokens and checks PKCE. Its /__e2e/authorize endpoint approves the
login for the identity in the `e2e_sub` / `e2e_email` cookies, so Playwright can sign in as any
synthetic user without a real identity provider. /__e2e/platform-role runs the real operator CLI
(`acp.cli`) with the migrator credentials, the only path that grants platform_owner.
Binds to 127.0.0.1 only.
"""

import os
import secrets
import sys
import time
from typing import Any
from urllib.parse import urlencode

import httpx2
import uvicorn
from fake_idp import CLIENT_ID, CLIENT_SECRET, ISSUER, FakeIdp
from fastapi import HTTPException, Request
from fastapi.responses import RedirectResponse
from pgsetup import prepare_database
from sqlalchemy import create_engine

from acp import cli
from acp.config import Settings
from acp.main import create_app
from acp.oidc import OidcClient

WEB = os.environ.get("ACP_E2E_WEB_URL", "http://127.0.0.1:4173")


def build() -> Any:
    admin_url = os.environ.get("ACP_TEST_ADMIN_URL")
    if os.environ.get("ACP_E2E") != "1" or not admin_url:
        sys.exit(
            "Refusing to start: set ACP_E2E=1 and ACP_TEST_ADMIN_URL (disposable server only)."
        )
    urls = prepare_database(admin_url)
    idp = FakeIdp()
    base_handle = idp.handle

    def handle(request: httpx2.Request) -> httpx2.Response:
        r = base_handle(request)
        if request.url.path.endswith("/.well-known/openid-configuration"):
            meta = r.json()
            meta["authorization_endpoint"] = f"{WEB}/api/__e2e/authorize"
            return httpx2.Response(200, json=meta)
        return r

    transport = httpx2.MockTransport(handle)
    settings = Settings(
        environment="development",
        public_url=WEB,
        allowed_origins=[WEB],
        oidc_issuer=ISSUER,
        oidc_client_id=CLIENT_ID,
        oidc_client_secret=CLIENT_SECRET,
        database_url=urls["app"].render_as_string(False),
        # Limiter stays on, sized for one browser test run from 127.0.0.1.
        rate_limit_auth_per_minute=300,
        rate_limit_api_per_minute=6000,
    )
    oidc = OidcClient(
        ISSUER,
        CLIENT_ID,
        CLIENT_SECRET,
        settings.redirect_uri,
        http=httpx2.Client(transport=transport),
    )
    app = create_app(settings, engine=create_engine(urls["app"]), oidc=oidc)

    @app.get("/__e2e/authorize", include_in_schema=False)
    def authorize(
        request: Request, state: str, nonce: str, code_challenge: str, redirect_uri: str
    ) -> RedirectResponse:
        sub, email = request.cookies.get("e2e_sub"), request.cookies.get("e2e_email")
        if not sub or not email or redirect_uri != settings.redirect_uri:
            raise HTTPException(400, "e2e identity cookies missing or bad redirect_uri")
        code = secrets.token_urlsafe(16)
        now = int(time.time())
        idp.codes[code] = {
            "challenge": code_challenge,
            "claims": {
                "iss": ISSUER,
                "aud": CLIENT_ID,
                "sub": sub,
                "iat": now,
                "exp": now + 300,
                "nonce": nonce,
                "email": email,
                "email_verified": True,
                "name": sub,
                "amr": ["pwd", "otp"],
            },
        }
        return RedirectResponse(f"{redirect_uri}?{urlencode({'code': code, 'state': state})}", 303)

    os.environ["ACP_MIGRATION_DATABASE_URL"] = urls["migrator"].render_as_string(False)

    @app.post("/__e2e/platform-role", include_in_schema=False)
    def platform_role(email: str, role: str) -> dict[str, int]:
        if role not in ("platform_owner", "consultant"):
            raise HTTPException(400, "bad role")
        return {"exit": cli.main(["platform-role", "grant", "--email", email, "--role", role])}

    return app


if __name__ == "__main__":
    uvicorn.run(build(), host="127.0.0.1", port=int(os.environ.get("ACP_E2E_PORT", "8000")))
