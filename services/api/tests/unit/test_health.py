from fastapi.testclient import TestClient

from app.main import create_app


def test_health_is_ok_without_database():
    client = TestClient(create_app())
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_openapi_is_served_under_api_prefix():
    client = TestClient(create_app())
    assert client.get("/api/openapi.json").status_code == 200
