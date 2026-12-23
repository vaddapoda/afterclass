"""Application configuration powered by pydantic-settings."""

import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_ENV_FILE = REPO_ROOT / ".env"

Environment = Literal["development", "staging", "production", "test"]
LogFormat = Literal["console", "json"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class Settings(BaseSettings):
    """Typed, environment-driven settings for the Afterclass backend.

    Values are read from process environment variables first, falling back to
    the repository root ``.env`` file when present.
    """

    model_config = SettingsConfigDict(
        env_file=DEFAULT_ENV_FILE,
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = Field(default="Afterclass API", description="Human-readable service name.")
    app_version: str = Field(default="0.1.0", description="Semantic version of the backend API.")
    app_env: Environment = Field(default="development", description="Runtime environment.")
    debug: bool = Field(default=False, description="Enable debug-mode diagnostics.")

    # API & HTTP server
    api_v1_prefix: str = Field(default="/api/v1", description="URL prefix for v1 API routes.")
    backend_host: str = Field(default="127.0.0.1", description="Bind host for Uvicorn.")
    backend_port: int = Field(default=8000, ge=1, le=65535, description="Bind port for Uvicorn.")
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default=["http://localhost:3000", "http://127.0.0.1:3000"],
        description="Allowed browser origins for CORS (comma-separated string or JSON list).",
    )

    # Logging
    log_level: LogLevel = Field(default="INFO", description="Root application log level.")
    log_format: LogFormat = Field(default="console", description="Log output format.")

    # Local storage (used by future ingestion features)
    storage_dir: Path = Field(
        default=REPO_ROOT / "storage",
        description="Base directory for local file storage during development.",
    )

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> object:
        """Allow CORS_ORIGINS to be supplied as a comma-separated string or JSON array."""
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                parsed = json.loads(stripped)
                if not isinstance(parsed, list):
                    raise ValueError("CORS_ORIGINS JSON value must be a list of strings.")
                return [str(origin).strip() for origin in parsed if str(origin).strip()]
            return [origin.strip() for origin in stripped.split(",") if origin.strip()]
        return value

    @field_validator("api_v1_prefix")
    @classmethod
    def normalize_api_prefix(cls, value: str) -> str:
        """Ensure the API prefix starts with '/' and has no trailing '/'."""
        prefix = value.strip()
        if not prefix.startswith("/"):
            prefix = f"/{prefix}"
        return prefix.rstrip("/") or "/api/v1"

    @field_validator("log_level", mode="before")
    @classmethod
    def normalize_log_level(cls, value: object) -> object:
        """Normalize log level names to uppercase."""
        if isinstance(value, str):
            return value.strip().upper()
        return value

    @property
    def is_production(self) -> bool:
        """Return True when running in the production environment."""
        return self.app_env == "production"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance for the current process."""
    return Settings()
