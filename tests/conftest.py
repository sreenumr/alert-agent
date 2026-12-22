import pytest
from fastapi.testclient import TestClient #testing fastapi without starting server

from app.config import settings
from app.main import create_app

@pytest.fixture(autouse=True)
def force_mock_llm(monkeypatch):
    """Tests always use the mock LLM, even if .env says ollama."""
    monkeypatch.setattr(settings, "llm_provider", "mock")


@pytest.fixture
def client(tmp_path):
    """A fresh app with its own temporary databases for each test."""
    return TestClient(create_app(data_dir=str(tmp_path)))


@pytest.fixture
def start_run(client):
    """Send an alert and return the response body."""
    def _start(alert="High CPU on server SERVER1", server=None):
        resp = client.post("/alerts", json={"alert": alert, "server": server})
        assert resp.status_code == 200
        return resp.json()
    return _start