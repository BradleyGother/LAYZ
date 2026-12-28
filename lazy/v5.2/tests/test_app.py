from fastapi.testclient import TestClient

from app import app

client = TestClient(app)


def test_health_check():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": "5.2.0"}


def test_home_page_loads():
    response = client.get("/")
    assert response.status_code == 200
    assert "LAZY 5.2" in response.text


def test_chat_rejects_empty_message():
    response = client.post("/api/chat", json={"message": ""})
    assert response.status_code == 422
