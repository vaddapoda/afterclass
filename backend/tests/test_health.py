"""Tests for root liveness and versioned API health endpoints."""

from datetime import datetime

from fastapi.testclient import TestClient


def test_liveness_probe(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert "X-Request-ID" in response.headers
    assert response.headers["X-Request-ID"]


def test_api_v1_health(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "Afterclass Test API"
    assert payload["version"] == "0.1.0-test"
    assert payload["environment"] == "test"
    assert payload["checks"] == {}
    # Ensure timestamp is valid ISO-8601 UTC.
    parsed_ts = datetime.fromisoformat(payload["timestamp"])
    assert parsed_ts.tzinfo is not None


def test_request_id_is_propagated(client: TestClient) -> None:
    custom_id = "req-trace-12345"
    response = client.get("/api/v1/health", headers={"X-Request-ID": custom_id})

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == custom_id


def test_cors_allows_configured_origin(client: TestClient) -> None:
    response = client.get(
        "/api/v1/health",
        headers={"Origin": "http://localhost:3000"},
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "X-Request-ID" in response.headers.get("access-control-expose-headers", "")
