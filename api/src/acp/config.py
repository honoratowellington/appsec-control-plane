"""Runtime settings. Values come from environment variables prefixed ACP_."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ACP_", env_file=".env", extra="ignore")

    environment: str = "development"
    # Application role: must NOT own tables and must NOT have BYPASSRLS (ADR-0005).
    database_url: str = "postgresql+psycopg://acp_app:acp_app_dev@127.0.0.1:5432/acp"
    allowed_hosts: list[str] = ["127.0.0.1", "localhost"]
    # Browser origins allowed to send state-changing requests (exact match).
    allowed_origins: list[str] = ["http://127.0.0.1:5173", "http://127.0.0.1:8000"]
    # Public URL of the web app; the API is reached under {public_url}/api.
    public_url: str = "http://127.0.0.1:5173"

    oidc_issuer: str = "http://127.0.0.1:8081/realms/acp-dev"
    oidc_client_id: str = "acp-api"
    oidc_client_secret: str = ""
    # `amr` values accepted as multi-factor (RFC 8176 names plus common IdP values).
    mfa_amr_values: list[str] = ["mfa", "otp", "hwk", "swk", "sc", "webauthn", "fpt", "face"]

    # New organizations require MFA unless this is false (local IdPs without `amr`).
    default_mfa_required: bool = True

    # Requests per client IP per minute (0 disables). "auth" covers login, callback and
    # invitation accept; "api" covers the rest. See acp/rate_limit.py.
    rate_limit_auth_per_minute: int = 30
    rate_limit_api_per_minute: int = 600

    session_ttl_minutes: int = 480
    login_ttl_minutes: int = 10
    invitation_ttl_days: int = 7
    max_orgs_per_user: int = 5
    max_pending_invitations_per_org: int = 200

    @property
    def cookie_secure(self) -> bool:
        return self.public_url.startswith("https://")

    @property
    def cookie_prefix(self) -> str:
        """`__Host-` over HTTPS: the browser then requires Secure, Path=/ and no Domain, so a
        sibling subdomain cannot plant or overwrite the session (ADR-0015)."""
        return "__Host-" if self.cookie_secure else ""

    @property
    def session_cookie(self) -> str:
        return f"{self.cookie_prefix}acp_session"

    @property
    def csrf_cookie(self) -> str:
        return f"{self.cookie_prefix}acp_csrf"

    @property
    def redirect_uri(self) -> str:
        return f"{self.public_url}/api/auth/callback"


@lru_cache
def get_settings() -> Settings:
    return Settings()
