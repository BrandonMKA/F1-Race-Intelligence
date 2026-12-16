import pytest
from fastapi.testclient import TestClient

from api.dependencies import get_database_connection
from api.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def offline_validation(monkeypatch):
    # FastAPI resolves dependencies even for a request with invalid query
    # parameters. No route under test should ever reach a SQL operation.
    monkeypatch.setitem(app.dependency_overrides, get_database_connection, object_stub)


def object_stub():
    return object()


def test_fastest_laps_rejects_invalid_limit() -> None:
    response = client.get("/api/analytics/events/1/fastest-laps?limit=0")

    assert response.status_code == 422


def test_fastest_laps_rejects_excessive_limit() -> None:
    response = client.get("/api/analytics/events/1/fastest-laps?limit=100")

    assert response.status_code == 422


def test_stints_rejects_long_driver_code() -> None:
    response = client.get("/api/analytics/events/1/stints" "?driver_code=VERSTAPPEN")

    assert response.status_code == 422
