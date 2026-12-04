"""Application configuration loaded from environment variables."""

from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET_KEY = "dev-insecure-secret-change-me"


class Settings(BaseSettings):
    """Runtime settings.

    Secrets must come from the environment. The defaults are safe for local
    development only and must not be used for a production deployment.
    """

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "School Ops Copilot"
    environment: str = "development"
    database_url: str = "sqlite:///./school_ops.db"
    cors_origins: str = "http://localhost:3000"
    llm_provider: str = "mock"
    llm_api_key: str | None = None
    llm_model: str | None = None
    llm_base_url: str | None = None

    secret_key: str = DEV_SECRET_KEY
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    seed_endpoint_enabled: bool = True

    # Password hashing. The iteration count is stored in each hash, so it can be
    # raised later without invalidating existing passwords. Tests lower it.
    password_iterations: int = 600_000

    # Two-factor authentication (TOTP).
    totp_issuer: str = "School Ops Copilot"
    mfa_token_expire_minutes: int = 5
    totp_max_failed_attempts: int = 5
    totp_lockout_minutes: int = 5
    recovery_code_count: int = 8

    @property
    def is_development(self) -> bool:
        """Return True when the application runs in development mode."""
        return self.environment.lower() == "development"

    @property
    def cors_origin_list(self) -> list[str]:
        """Return the configured CORS origins as a clean list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @model_validator(mode="after")
    def reject_insecure_production_secret(self) -> "Settings":
        """Refuse to start in production with the bundled development secret."""
        if not self.is_development and self.secret_key == DEV_SECRET_KEY:
            raise ValueError("SECRET_KEY must be set to a private value outside development.")
        return self


@lru_cache
def get_settings() -> Settings:
    """Return the cached settings instance."""
    return Settings()


settings = get_settings()
