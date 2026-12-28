"""API-level compatibility tests that do not require a running Ollama service or hardware."""
from fastapi.testclient import TestClient

import app as lazy_app


def test_health_endpoint_reports_application_version():
    with TestClient(lazy_app.app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["version"] == lazy_app.app.version


def test_chat_endpoint_uses_configured_text_model(monkeypatch):
    calls = {}

    async def fake_ollama_chat(model, messages):
        calls["model"] = model
        calls["messages"] = messages
        return "Test reply"

    monkeypatch.setattr(lazy_app, "ollama_chat", fake_ollama_chat)

    with TestClient(lazy_app.app) as client:
        response = client.post(
            "/api/chat",
            json={
                "message": "Hello",
                "history": [{"role": "user", "content": "Earlier question"}],
            },
        )

    assert response.status_code == 200
    assert response.json() == {"response": "Test reply"}
    assert calls["model"] == lazy_app.OLLAMA_MODEL
    assert calls["messages"] == [
        {"role": "user", "content": "Earlier question"},
        {"role": "user", "content": "Hello"},
    ]


def test_chat_endpoint_rejects_empty_message():
    with TestClient(lazy_app.app) as client:
        response = client.post("/api/chat", json={"message": "   "})

    assert response.status_code == 422


def test_screen_analysis_uses_configured_vision_model_and_captured_image(monkeypatch):
    calls = {}

    monkeypatch.setattr(lazy_app, "capture_screen", lambda: "fake-image-data")

    async def fake_ollama_chat(model, messages):
        calls["model"] = model
        calls["messages"] = messages
        return "A test screen description"

    monkeypatch.setattr(lazy_app, "ollama_chat", fake_ollama_chat)

    with TestClient(lazy_app.app) as client:
        response = client.post(
            "/api/desktop/ask-screen",
            json={"question": "What is on screen?"},
        )

    assert response.status_code == 200
    assert response.json() == {"response": "A test screen description"}
    assert calls["model"] == lazy_app.VISION_MODEL
    assert calls["messages"] == [
        {
            "role": "user",
            "content": "What is on screen?",
            "images": ["fake-image-data"],
        }
    ]


def test_desktop_api_rejects_non_local_clients():
    client = TestClient(lazy_app.app, client=("192.0.2.10", 12345))

    response = client.get("/api/voice/status")

    assert response.status_code == 403


def test_shutdown_endpoint_stops_voice_engine(monkeypatch):
    class FakeVoice:
        def __init__(self):
            self.shutdown_called = False

        def shutdown(self):
            self.shutdown_called = True

    fake_voice = FakeVoice()
    monkeypatch.setattr(lazy_app, "voice", fake_voice)

    with TestClient(lazy_app.app) as client:
        response = client.post("/api/shutdown")

    assert response.status_code == 200
    assert response.json()["status"] == "shutting_down"
    assert fake_voice.shutdown_called
