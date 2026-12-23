"""Tests for centralized JSON error handling."""

from http import HTTPStatus

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.errors import AppError
from app.main import create_app


def test_not_found_returns_standard_error_envelope(client: TestClient) -> None:
    response = client.get("/api/v1/does-not-exist")

    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "not_found"
    assert body["error"]["request_id"] == response.headers["X-Request-ID"]


def test_custom_app_error_handler(test_settings: Settings) -> None:
    app = create_app(settings=test_settings)

    @app.get("/boom")
    async def boom() -> None:
        raise AppError(
            "Sample domain failure",
            status_code=HTTPStatus.BAD_REQUEST,
            code="sample_failure",
            details={"field": "lecture_id"},
        )

    with TestClient(app) as client:
        response = client.get("/boom", headers={"X-Request-ID": "trace-app-err"})

    assert response.status_code == 400
    assert response.json() == {
        "error": {
            "code": "sample_failure",
            "message": "Sample domain failure",
            "request_id": "trace-app-err",
            "details": {"field": "lecture_id"},
        }
    }


def test_unhandled_exception_returns_safe_500(test_settings: Settings) -> None:
    app = create_app(settings=test_settings)

    @app.get("/crash")
    async def crash() -> None:
        raise RuntimeError("sensitive internal detail")

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/crash", headers={"X-Request-ID": "trace-500"})

    assert response.status_code == 500
    body = response.json()
    assert body["error"]["code"] == "internal_server_error"
    assert body["error"]["message"] == "An unexpected internal error occurred."
    assert body["error"]["request_id"] == "trace-500"
    assert response.headers["X-Request-ID"] == "trace-500"
    assert "sensitive" not in response.text
