"""Shared pytest fixtures for backend API tests."""

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def test_settings() -> Settings:
    """Return isolated test settings independent from any local .env file."""
    return Settings(
        _env_file=None,
        app_name="Afterclass Test API",
        app_version="0.1.0-test",
        app_env="test",
        debug=False,
        log_level="WARNING",
        log_format="console",
        cors_origins=["http://localhost:3000"],
    )


@pytest.fixture
def client(test_settings: Settings) -> Generator[TestClient, None, None]:
    """Yield a FastAPI TestClient wired with isolated test settings."""
    app = create_app(settings=test_settings)
    with TestClient(app) as test_client:
        yield test_client
