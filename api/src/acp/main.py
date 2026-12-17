"""FastAPI application factory."""

from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel
from sqlalchemy import Engine
from starlette.middleware.trustedhost import TrustedHostMiddleware

from acp import (
    __version__,
    auth_routes,
    code_routes,
    consultant_routes,
    demo_routes,
    export_routes,
    gate_routes,
    inventory_routes,
    log_redaction,
    metrics_routes,
    org_routes,
    platform_routes,
    policy_routes,
    search_routes,
)
from acp.config import Settings, get_settings
from acp.db import make_engine
from acp.oidc import OidcClient
from acp.rate_limit import RateLimitMiddleware
from acp.security_headers import SecurityHeadersMiddleware

IntegrationState = Literal[
    "not_available", "not_connected", "pending", "healthy", "error", "revoked"
]


class Health(BaseModel):
    status: Literal["ok"]
    version: str


class Capability(BaseModel):
    id: str
    state: IntegrationState
    note: str


class Meta(BaseModel):
    version: str
    environment: str
    merge_authorization: Literal["disabled"]
    capabilities: list[Capability]


# Honest capability report (ADR-0004, ADR-0008, ADR-0021): only SARIF import from the
# customer's CI exists; nothing else external is wired.
CAPABILITIES = [
    Capability(id="scm.github", state="not_available", note="GitHub App planned for v0.4"),
    Capability(
        id="scanners",
        # Available: each organization connects its repository from its own CI.
        state="not_connected",
        note="SARIF import from the customer's CI (Semgrep, Gitleaks, Trivy); the platform "
        "never clones nor runs code (ADR-0021)",
    ),
    Capability(
        id="policy.enforcement",
        state="not_connected",
        note="Merge gate as a required check in the customer's CI (ADR-0022); monitor mode is "
        "the default and no SCM setting is changed by the platform",
    ),
    Capability(id="tickets", state="not_available", note="Planned for v0.6"),
    Capability(id="ai", state="not_available", note="Disabled by default (ADR-0010)"),
]


def create_app(
    settings: Settings | None = None,
    engine: Engine | None = None,
    oidc: OidcClient | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    log_redaction.install()
    docs = settings.environment == "development"
    app = FastAPI(
        title="AppSec Control Plane API",
        version=__version__,
        docs_url="/docs" if docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if docs else None,
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)
    if settings.rate_limit_auth_per_minute > 0 and settings.rate_limit_api_per_minute > 0:
        app.add_middleware(
            RateLimitMiddleware,
            auth_per_minute=settings.rate_limit_auth_per_minute,
            api_per_minute=settings.rate_limit_api_per_minute,
        )
    # Outermost: headers also apply to 429 and other early responses.
    app.add_middleware(SecurityHeadersMiddleware, hsts=settings.cookie_secure)
    app.state.settings = settings
    app.state.engine = engine or make_engine(settings.database_url)
    app.state.oidc = oidc or OidcClient(
        settings.oidc_issuer,
        settings.oidc_client_id,
        settings.oidc_client_secret,
        settings.redirect_uri,
    )
    app.include_router(auth_routes.router)
    app.include_router(org_routes.router)
    app.include_router(inventory_routes.router)
    app.include_router(demo_routes.router)
    app.include_router(policy_routes.router)
    app.include_router(search_routes.router)
    app.include_router(consultant_routes.router)
    app.include_router(platform_routes.router)
    # Before code_routes: /findings/sla and /findings/metrics must win over /findings/{id}.
    app.include_router(metrics_routes.router)
    app.include_router(code_routes.router)
    app.include_router(code_routes.ingest_router)
    app.include_router(gate_routes.router)
    app.include_router(export_routes.router)
    app.include_router(gate_routes.ingest_router)

    @app.get("/health", response_model=Health)
    def health() -> Health:
        return Health(status="ok", version=__version__)

    @app.get("/v1/meta", response_model=Meta)
    def meta() -> Meta:
        return Meta(
            version=__version__,
            environment=settings.environment,
            merge_authorization="disabled",
            capabilities=CAPABILITIES,
        )

    return app


app = create_app()
