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

    llm_provider: str = "ollama"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "mimo-v2.6:latest"
    ollama_timeout: float = 300.0

    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.8-flash"
    gemini_timeout: float = 300.0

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

    # Local storage (used by lecture ingestion and SQLite metadata)
    storage_dir: Path = Field(
        default=REPO_ROOT / "storage",
        description="Base directory for local file storage during development.",
    )
    database_path: Path | None = Field(
        default=None,
        description="SQLite database file path (defaults to <storage_dir>/afterclass.db).",
    )
    audio_storage_dir: Path | None = Field(
        default=None,
        description="Directory for uploaded lecture audio (defaults to <storage_dir>/audio).",
    )

    # Audio upload constraints
    max_upload_size_mb: int = Field(
        default=250,
        ge=1,
        le=2048,
        description="Maximum allowed uploaded audio file size in megabytes.",
    )
    upload_chunk_size_bytes: int = Field(
        default=1024 * 1024,
        ge=65536,
        le=16 * 1024 * 1024,
        description="Streaming chunk size in bytes used when writing uploads to disk.",
    )
    allowed_audio_extensions: Annotated[list[str], NoDecode] = Field(
        default=["mp3", "wav", "m4a", "webm"],
        description="Allowed audio file extensions (without leading dot).",
    )

    # Transcription (local MLX Whisper on Apple Silicon)
    stt_provider: Literal["mlx_whisper"] = Field(
        default="mlx_whisper",
        description="Active speech-to-text provider implementation.",
    )
    whisper_model: str = Field(
        default="mlx-community/whisper-large-v3-turbo",
        description="Hugging Face repo or local path for the MLX Whisper model.",
    )
    whisper_allow_model_download: bool = Field(
        default=False,
        description=(
            "Allow automatic download of Whisper weights from Hugging Face Hub when missing. "
            "Disabled by default to prevent unexpected multi-GB downloads."
        ),
    )
    whisper_language: str | None = Field(
        default=None,
        description="Optional ISO 639-1 language code for Whisper (None auto-detects).",
    )
    whisper_initial_prompt: str | None = Field(
        default=None,
        description=(
            "Optional initial prompt passed to Whisper to bias recognition toward "
            "domain or course-specific vocabulary. Left empty by default."
        ),
    )
    ffmpeg_path: str | None = Field(
        default=None,
        description="Optional explicit path to the ffmpeg executable.",
    )
    ffprobe_path: str | None = Field(
        default=None,
        description="Optional explicit path to the ffprobe executable.",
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

    @field_validator("allowed_audio_extensions", mode="before")
    @classmethod
    def parse_allowed_audio_extensions(cls, value: object) -> object:
        """Allow ALLOWED_AUDIO_EXTENSIONS to be CSV or JSON list and normalize lowercase."""
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                parsed = json.loads(stripped)
                if not isinstance(parsed, list):
                    raise ValueError("ALLOWED_AUDIO_EXTENSIONS JSON value must be a list.")
                items = [str(item) for item in parsed]
            else:
                items = stripped.split(",")
            return [item.strip().lower().lstrip(".") for item in items if item.strip()]
        if isinstance(value, list):
            return [str(item).strip().lower().lstrip(".") for item in value if str(item).strip()]
        return value

    @field_validator("whisper_language", "whisper_initial_prompt", mode="before")
    @classmethod
    def normalize_optional_str(cls, value: object) -> object:
        """Convert blank strings to None for optional string settings."""
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    @property
    def resolved_database_path(self) -> Path:
        """Return the effective SQLite database file path."""
        return self.database_path or (self.storage_dir / "afterclass.db")

    @property
    def resolved_audio_storage_dir(self) -> Path:
        """Return the effective directory for uploaded lecture audio files."""
        return self.audio_storage_dir or (self.storage_dir / "audio")

    @property
    def max_upload_size_bytes(self) -> int:
        """Return the upload size limit in bytes."""
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def is_production(self) -> bool:
        """Return True when running in the production environment."""
        return self.app_env == "production"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance for the current process."""
    return Settings()
