"""Application configuration loaded from environment variables."""

import os
from functools import lru_cache
from urllib.parse import quote

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "Resolvanta"
    APP_ENV: str = "development"
    DEBUG: bool = False
    ENABLE_DOCS: bool = True
    SECRET_KEY: str = "dev-only-change-before-production-32chars"

    # Database (MySQL / MariaDB locally; TiDB Cloud later via env vars)
    DB_HOST: str = "127.0.0.1"
    DB_PORT: int = 3306
    DB_USER: str = "resolvanta_user"
    DB_PASSWORD: str = ""
    DB_NAME: str = "resolvanta_local"
    DB_SSL_CA: str = ""
    DB_SSL_ENABLED: bool = False
    DATABASE_URL_OVERRIDE: str = ""

    # Session & Cookies
    SESSION_COOKIE_NAME: str = "resolvanta_session"
    SESSION_TTL_HOURS: int = 12
    GUEST_SESSION_TTL_HOURS: int = 24
    REOPEN_WINDOW_DAYS: int = 14
    MAX_REQUEST_BODY_BYTES: int = 1048576
    SECURE_COOKIES: bool = False

    # CORS & Proxy
    CORS_ALLOW_ORIGINS: str = "http://localhost:5173"
    TRUSTED_PROXY_HOPS: int = 1

    # Rate Limiting
    LOGIN_RATE_LIMIT: int = 10
    LOGIN_RATE_WINDOW_SECONDS: int = 300
    API_RATE_LIMIT: int = 120
    API_RATE_WINDOW_SECONDS: int = 60

    # Private Local Service Monitoring (disabled in production and public lab routes by default)
    MONITORING_ENABLED: bool = True
    PRIVATE_LAB_PUBLIC_ENABLED: bool = False
    DIAGNOSTICS_PUBLIC_ALLOWLIST: str = "example.com,www.example.com,httpbin.org,jsonplaceholder.typicode.com"
    DIAGNOSTICS_DENYLIST: str = "localhost,localhost.localdomain,resolvanta.local,resolvanta.com,www.resolvanta.com"
    DIAGNOSTICS_DEFAULT_TIER: str = "guest_passive"
    DIAGNOSTICS_CAPTCHA_ENABLED: bool = False

    # Cloudflare Turnstile Secure Workspace Entry (official test keys for localhost only; fail closed in prod)
    TURNSTILE_ENABLED: bool = True
    TURNSTILE_SITE_KEY: str = "1x00000000000000000000AA"
    TURNSTILE_SECRET_KEY: str = "1x0000000000000000000000000000000AA"
    TURNSTILE_ALLOWED_HOSTNAMES: str = "localhost,127.0.0.1"
    TURNSTILE_EXPECTED_ACTION: str = "workspace_entry"
    TURNSTILE_TOKEN_MAX_AGE_SECONDS: int = 300

    # Resolve AI (External AI strictly disabled in production; configurable in local dev)
    # Set only for a dedicated Gemini project with cloud billing disabled.
    GEMINI_UNBILLED_PROJECT_CONFIRMED: bool = False
    AI_EXTERNAL_ENABLED: bool = False

    @field_validator("AI_EXTERNAL_ENABLED", mode="before")
    @classmethod
    def parse_ai_external(cls, value: object) -> bool:
        """Parse boolean flag cleanly; production enforcement happens in is_production checks."""
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() in {"1", "true", "yes", "on"}

    AI_PROVIDER: str = "local"
    AI_SECONDARY_PROVIDER: str = ""
    OPENROUTER_API_KEY: str = ""
    OPENROUTER_MODEL: str = ""
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = ""
    AI_TIMEOUT_SECONDS: int = 25
    AI_MAX_TOKENS: int = 600
    AI_RATE_LIMIT: int = 15
    AI_RATE_WINDOW_SECONDS: int = 600

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def is_production(self) -> bool:
        return self.APP_ENV.lower() == "production" or (
            os.environ.get("RENDER", "").lower() == "true"
            and os.environ.get("PYTEST_CURRENT_TEST") is None
        )

    @property
    def cors_origins_list(self) -> list[str]:
        origins = [o.strip().rstrip("/") for o in self.CORS_ALLOW_ORIGINS.split(",") if o.strip()]
        render_url = os.environ.get("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
        if render_url.startswith(("http://", "https://")) and "*" not in render_url and render_url not in origins:
            origins.append(render_url)
        return origins

    @property
    def sqlalchemy_database_url(self) -> str:
        if self.DATABASE_URL_OVERRIDE:
            return self.DATABASE_URL_OVERRIDE
        user = quote(self.DB_USER, safe="")
        pwd = quote(self.DB_PASSWORD, safe="")
        return f"mysql+pymysql://{user}:{pwd}@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}?charset=utf8mb4"


@lru_cache
def get_settings() -> Settings:
    return Settings()
