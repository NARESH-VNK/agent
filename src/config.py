"""Single application configuration loaded from src/.env."""

import json
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import (
    BaseSettings,
    NoDecode,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)


class Settings(BaseSettings):
    """Typed runtime settings for FastAPI API and MCP server."""

    model_config = SettingsConfigDict(
        env_file="src/.env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        # Prioritize src/.env over stale OS environment variables while keeping init kwargs highest.
        return (init_settings, dotenv_settings, env_settings, file_secret_settings)

    APP_NAME: str = "DataPilot AI"
    APP_VERSION: str = "0.1.0"
    ENVIRONMENT: Literal["development", "staging", "production", "test"] = "development"

    # FastAPI server
    HOST: str = "0.0.0.0"
    PORT: int = 5000

    # Separate MCP server
    MCP_HOST: str = "0.0.0.0"
    MCP_PORT: int = 2000
    MCP_PATH: str = "/mcp"

    LOG_LEVEL: str = "INFO"

    CORS_ORIGINS: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )

    # Optional default connection URL preloaded into memory at startup (leave blank for UI-only connect)
    DEFAULT_CONNECTION_URL: str | None = None

    # Async OpenAI configuration (loaded from src/.env)
    OPENAI_API_KEY: str | None = None
    OPENAI_MODEL: str = "gpt-4o-mini"
    OPENAI_TEMPERATURE: float = 0.0
    OPENAI_TIMEOUT_SECONDS: float = 30.0
    OPENAI_MAX_RETRIES: int = 2

    # Multi-agent workflow bounds
    MAX_SQL_CORRECTION_RETRIES: int = 2
    MAX_RESULT_RETRIES: int = 1
    MAX_AGENT_STEPS: int = 12
    MAX_CHAT_HISTORY_ITEMS: int = 50

    # Cloud & local relational DB safety and execution limits
    ALLOW_LOCAL_DB_HOSTS: bool = True
    CONNECTION_TEST_TIMEOUT_SECONDS: int = 10
    QUERY_TIMEOUT_SECONDS: int = 15
    MAX_PREVIEW_ROWS: int = 50
    MAX_RESULT_ROWS: int = 500
    MAX_RESULT_BYTES: int = 1_048_576
    PROFILE_SAMPLE_ROWS: int = 1000
    MAX_CACHED_QUERY_RESULTS: int = 50

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: object) -> list[str]:
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return ["http://localhost:3000", "http://127.0.0.1:3000"]
            if stripped.startswith("["):
                parsed = json.loads(stripped)
                if isinstance(parsed, list):
                    return [str(item).strip() for item in parsed if str(item).strip()]
            return [item.strip() for item in stripped.split(",") if item.strip()]
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        return ["http://localhost:3000", "http://127.0.0.1:3000"]


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()


settings = get_settings()
HOST = settings.HOST
PORT = settings.PORT

__all__ = ["HOST", "PORT", "Settings", "get_settings", "settings"]
