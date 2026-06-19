from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app


def test_health_endpoint() -> None:
    client = TestClient(app)
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "api"}


def test_preflight_endpoint() -> None:
    client = TestClient(app)
    response = client.get("/api/v1/preflight")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] in {"ok", "warning"}
    assert {item["name"] for item in body["checks"]} >= {"backend", "database", "providers"}

