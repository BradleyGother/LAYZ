from fastapi.testclient import TestClient
import app

def test_health():
    with TestClient(app.app) as client:
        response=client.get("/health")
    assert response.status_code==200
    assert response.json()["version"]=="6.0.5"

def test_desktop_routes_are_local_only():
    client=TestClient(app.app,client=("192.0.2.9",1234))
    assert client.get("/api/agent/status").status_code==403
    assert client.post("/api/agent/stop").status_code==403

def test_empty_task_rejected():
    with TestClient(app.app) as client:
        response=client.post("/api/agent/start",json={"task":" "})
    assert response.status_code==422

def test_agent_status_shape():
    with TestClient(app.app) as client:
        response=client.get("/api/agent/status")
    assert response.status_code==200
    assert response.json()["state"]=="idle"

def test_voice_engine_stop_phrase_requests_agent_stop():
    from voice_engine import VoiceEngine
    calls=[]
    engine=VoiceEngine(on_stop=lambda: calls.append("stop"))
    phrases=[]
    engine._handle_phrase(phrases,"stop task")
    assert phrases==["stop task"]
    assert calls==["stop"]
    assert engine._stop.is_set()

def test_voice_engine_normal_phrase_does_not_stop_agent():
    from voice_engine import VoiceEngine
    calls=[]
    engine=VoiceEngine(on_stop=lambda: calls.append("stop"))
    phrases=[]
    engine._handle_phrase(phrases,"open notepad")
    assert phrases==["open notepad"]
    assert calls==[]

def test_voice_stop_phrase_stops_agent(monkeypatch):
    class FakeVoice:
        def stop(self,cancel=False):
            return {"state":"recognized","transcript":"stop task"}
        def shutdown(self):
            pass
    class FakeAgent:
        def __init__(self): self.called=False
        def stop(self):
            self.called=True
            return {"state":"stopping"}
    fake=FakeAgent()
    monkeypatch.setattr(app,"voice",FakeVoice())
    monkeypatch.setattr(app,"agent",fake)
    with TestClient(app.app) as client:
        response=client.post("/api/voice/stop")
    assert response.status_code==200
    assert response.json()["transcript"]=="Stop command received."
    assert fake.called

def test_voice_speak_endpoint_uses_local_voice_engine(monkeypatch):
    class FakeVoice:
        def __init__(self): self.spoken=[]
        def speak(self,text): self.spoken.append(text)
        def shutdown(self): pass
    fake=FakeVoice()
    monkeypatch.setattr(app,"voice",fake)
    with TestClient(app.app) as client:
        response=client.post("/api/voice/speak",json={"text":"Task completed."})
    assert response.status_code==200
    assert response.json()=={"status":"spoken"}
    assert fake.spoken==["Task completed."]

def test_voice_speak_rejects_empty_text():
    with TestClient(app.app) as client:
        response=client.post("/api/voice/speak",json={"text":" "})
    assert response.status_code==422

def test_update_check_endpoint_returns_manifest_status(monkeypatch):
    monkeypatch.setattr(app, "check_for_updates", lambda version: {
        "current_version": version,
        "latest_version": "6.0.5",
        "update_available": True,
        "notes": "Updater test",
    })
    with TestClient(app.app) as client:
        response = client.get("/api/update/check")
    assert response.status_code == 200
    assert response.json()["update_available"] is True
    assert response.json()["latest_version"] == "6.0.5"

def test_update_routes_are_local_only():
    client = TestClient(app.app, client=("192.0.2.9", 1234))
    assert client.get("/api/update/check").status_code == 403
    assert client.post("/api/update/install").status_code == 403

def test_homepage_displays_installed_version():
    with TestClient(app.app) as client:
        response = client.get("/")
    assert response.status_code == 200
    assert "<title>LAZY 6.0.5</title>" in response.text
    assert "<h1>LAZY 6.0.5 <small>Development</small></h1>" in response.text

def test_homepage_shows_preview_info_placeholder_without_broken_image():
    with TestClient(app.app) as client:
        response = client.get("/")
    assert response.status_code == 200
    assert 'id="screenPlaceholder"' in response.text
    assert 'class="info-icon"' in response.text
    assert "Desktop preview appears when refreshed." in response.text
    assert 'id="screen" class="screen" alt="Desktop screen preview" hidden' in response.text
