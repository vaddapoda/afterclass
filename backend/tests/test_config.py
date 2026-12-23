"""Tests for typed Settings parsing and validation."""

import pytest

from app.core.config import Settings


def test_default_settings_ignore_env_file() -> None:
    settings = Settings(_env_file=None)

    assert settings.app_name == "Afterclass API"
    assert settings.api_v1_prefix == "/api/v1"
    assert settings.backend_port == 8000
    assert "http://localhost:3000" in settings.cors_origins
    assert settings.is_production is False


def test_cors_origins_parses_csv_string(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:3000, https://afterclass.app")
    settings = Settings(_env_file=None)

    assert settings.cors_origins == ["http://localhost:3000", "https://afterclass.app"]


def test_cors_origins_parses_json_array(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", '["http://localhost:3000", "http://127.0.0.1:3001"]')
    settings = Settings(_env_file=None)

    assert settings.cors_origins == ["http://localhost:3000", "http://127.0.0.1:3001"]


def test_api_prefix_and_log_level_normalization() -> None:
    settings = Settings(_env_file=None, api_v1_prefix="api/v2/", log_level="debug")

    assert settings.api_v1_prefix == "/api/v2"
    assert settings.log_level == "DEBUG"


def test_production_flag() -> None:
    settings = Settings(_env_file=None, app_env="production")

    assert settings.is_production is True
