"""Runtime settings. Values come from environment variables prefixed ACP_."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ACP_", env_file=".env", extra="ignore")

    environment: str = "development"
    # Application role: must NOT own tables and must NOT have BYPASSRLS (ADR-0005).
    database_url: str = "postgresql+psycopg://acp_app:acp_app_dev@127.0.0.1:5432/acp"
    allowed_hosts: list[str] = ["127.0.0.1", "localhost"]
    oidc_issuer: str = "http://127.0.0.1:8081/realms/acp-dev"


@lru_cache
def get_settings() -> Settings:
    return Settings()
