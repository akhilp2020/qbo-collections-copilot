"""Application configuration."""
import importlib.util
import os
import sys

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings."""

    APP_NAME: str = "qbo-collections-copilot"
    APP_VERSION: str = "0.1.0"
    APP_ENV: str = "dev"
    LOG_LEVEL: str = "INFO"
    DB_URL: str = "sqlite:////data/app.db"
    SESSION_SECRET: str = "change-me"
    APP_BASE_URL: str = "http://localhost:8000"

    # Encryption (REQUIRED - validated on startup)
    APP_ENCRYPTION_KEY: str = ""

    # Intuit OAuth
    INTUIT_CLIENT_ID: str = ""
    INTUIT_CLIENT_SECRET: str = ""
    INTUIT_REDIRECT_URL: str = "http://localhost:8000/api/auth/qbo/callback"
    INTUIT_ENV: str = "sandbox"  # sandbox or production
    INTUIT_SCOPES: str = "com.intuit.quickbooks.accounting"

    # Tenant
    TENANT_NAME: str = "Default Tenant"

    # PDF Caching (Milestone 4)
    PDF_CACHE_TTL_MINUTES: int = 0  # 0 = no caching (default)

    # Security (Milestone 5)
    API_KEY: str = ""  # Optional - if set, requires X-API-Key header for /api/* endpoints

    # Reliability (Milestone 5)
    QBO_CONNECT_TIMEOUT: int = 5  # seconds
    QBO_READ_TIMEOUT: int = 30  # seconds
    QBO_MAX_RETRIES: int = 3
    QBO_CIRCUIT_BREAKER_THRESHOLD: int = 5  # failures before circuit opens
    QBO_CIRCUIT_BREAKER_TIMEOUT: int = 60  # seconds to wait before retry

    # LLM Configuration
    LLM_PROVIDER: str = "none"  # none | openai
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"
    OPENAI_BASE_URL: str = ""

    model_config = SettingsConfigDict(env_file=".env", case_sensitive=True, extra="ignore")

    @field_validator("INTUIT_SCOPES")
    @classmethod
    def validate_scopes(cls, v: str) -> str:
        """Validate OAuth scopes are not empty."""
        if not v or not v.strip():
            raise ValueError("INTUIT_SCOPES cannot be empty")
        return v

    @property
    def intuit_auth_url(self) -> str:
        """Get Intuit authorization URL based on environment."""
        if self.INTUIT_ENV == "production":
            return "https://appcenter.intuit.com/connect/oauth2"
        return "https://appcenter.intuit.com/connect/oauth2"

    @property
    def intuit_token_url(self) -> str:
        """Get Intuit token URL based on environment."""
        if self.INTUIT_ENV == "production":
            return "https://oauth.platform.intuit.com/oauth2/v1/tokens/bearer"
        return "https://oauth.platform.intuit.com/oauth2/v1/tokens/bearer"

    def validate_encryption_key(self) -> None:
        """Validate encryption key meets security requirements.

        Call this at application startup to fail fast if key is invalid.
        """
        if not self.APP_ENCRYPTION_KEY:
            print("ERROR: APP_ENCRYPTION_KEY is required but not set", file=sys.stderr)
            print("Set APP_ENCRYPTION_KEY in your .env file (minimum 32 characters)", file=sys.stderr)
            print("Generate with: openssl rand -base64 32", file=sys.stderr)
            sys.exit(1)

        if len(self.APP_ENCRYPTION_KEY) < 32:
            print(
                f"ERROR: APP_ENCRYPTION_KEY must be at least 32 characters (got {len(self.APP_ENCRYPTION_KEY)})",
                file=sys.stderr,
            )
            print("Generate a secure key with: openssl rand -base64 32", file=sys.stderr)
            sys.exit(1)

    @property
    def llm_provider_normalized(self) -> str:
        """Normalized LLM provider name."""
        return (self.LLM_PROVIDER or "none").strip().lower()

    @property
    def llm_enabled(self) -> bool:
        """Whether LLM path should be enabled."""
        return self.llm_provider_normalized == "openai" and bool((self.OPENAI_API_KEY or "").strip())

    @property
    def llm_reason(self) -> str:
        """Why LLM is enabled/disabled (for status/debug)."""
        if self.llm_provider_normalized != "openai":
            return "disabled"
        if not (self.OPENAI_API_KEY or "").strip():
            return "missing_api_key"
        return "enabled"


def get_runtime_llm_config() -> dict[str, str | bool]:
    """Resolve LLM runtime config from env with Settings fallback.

    Reading env at runtime keeps behavior testable with monkeypatched env vars.
    """
    if "LLM_PROVIDER" in os.environ:
        provider_raw = os.environ.get("LLM_PROVIDER", "")
    else:
        provider_raw = settings.LLM_PROVIDER or "none"
    provider = provider_raw.strip().lower()

    if "OPENAI_API_KEY" in os.environ:
        api_key_raw = os.environ.get("OPENAI_API_KEY", "")
    else:
        api_key_raw = settings.OPENAI_API_KEY or ""
    api_key = api_key_raw.strip()

    if "OPENAI_MODEL" in os.environ:
        model_raw = os.environ.get("OPENAI_MODEL", "")
    else:
        model_raw = settings.OPENAI_MODEL or "gpt-4o-mini"
    model = model_raw.strip() or "gpt-4o-mini"

    openai_package_installed = importlib.util.find_spec("openai") is not None

    enabled = provider == "openai" and bool(api_key) and openai_package_installed
    if provider != "openai":
        reason = "disabled"
    elif not api_key:
        reason = "missing_api_key"
    elif not openai_package_installed:
        reason = "missing_openai_package"
    else:
        reason = "enabled"

    return {
        "provider": provider,
        "enabled": enabled,
        "reason": reason,
        "model": model,
        "openai_package_installed": openai_package_installed,
    }


settings = Settings()
