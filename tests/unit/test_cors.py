import json

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings
from app.infra.api.app import create_app

ORIGINS = ["http://localhost:3000", "https://*.example.com", "https://*.test.org:8443"]


@pytest.fixture(autouse=True)
def environment(monkeypatch):
    monkeypatch.setenv("DB_URL", "postgresql+asyncpg://localhost/test")
    monkeypatch.setenv("CORS_ALLOW_ORIGINS", json.dumps(ORIGINS))


@pytest.fixture
def client():
    return TestClient(create_app(Settings()))


@pytest.mark.parametrize(
    "origin",
    [
        "*",
        "https://*",
        "https://*.*.example.com",
        "https://a*/",
        "https://a.com/path",
        "ftp://example.com",
        "https://user@example.com",
        "https://a:65536",
        "https://.example.com",
    ],
)
def test_invalid_origin(monkeypatch, origin):
    monkeypatch.setenv("CORS_ALLOW_ORIGINS", json.dumps([origin]))
    with pytest.raises(ValidationError, match="CORS_ALLOW_ORIGINS"):
        Settings()


def test_disabled(monkeypatch):
    monkeypatch.setenv("CORS_ALLOW_ORIGINS", "[]")
    client = TestClient(create_app(Settings()))
    response = client.options(
        "/health-check/live",
        headers={"Origin": ORIGINS[0], "Access-Control-Request-Method": "GET"},
    )
    assert response.status_code == 405
    assert "access-control-allow-origin" not in response.headers


@pytest.mark.parametrize(
    "origin", [ORIGINS[0], "https://my-app.example.com", "https://a.test.org:8443"]
)
def test_allowed(client, origin):
    response = client.get("/health-check/live", headers={"Origin": origin})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin
    assert "access-control-allow-credentials" not in response.headers
    assert "access-control-expose-headers" not in response.headers


@pytest.mark.parametrize(
    "origin",
    [
        "https://example.com",
        "https://a.b.example.com",
        "https://a.example.com.evil",
        "https://aXexample.com",
        "http://a.example.com",
        "https://a.test.org",
        "http://localhost:3001",
    ],
)
def test_denied(client, origin):
    response = client.get("/health-check/live", headers={"Origin": origin})
    assert "access-control-allow-origin" not in response.headers


@pytest.mark.parametrize(
    ("method", "headers", "status"),
    [
        ("PATCH", "Authorization, Content-Type", 200),
        ("TRACE", "Authorization", 400),
        ("GET", "X-Unknown", 400),
    ],
)
def test_preflight(client, method, headers, status):
    response = client.options(
        "/api/v1/users",
        headers={
            "Origin": ORIGINS[0],
            "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": headers,
        },
    )
    assert response.status_code == status
    assert response.headers["access-control-allow-origin"] == ORIGINS[0]
    assert response.headers["access-control-max-age"] == "600"
    assert (
        response.headers["access-control-allow-methods"]
        == "GET, POST, PUT, PATCH, DELETE, OPTIONS"
    )
