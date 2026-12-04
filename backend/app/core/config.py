"""Application configuration loaded from environment variables."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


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

    @property
    def cors_origin_list(self) -> list[str]:
        """Return the configured CORS origins as a clean list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return the cached settings instance."""
    return Settings()


settings = get_settings()
