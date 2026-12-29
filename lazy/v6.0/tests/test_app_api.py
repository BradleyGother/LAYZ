from fastapi.testclient import TestClient
import app

def test_health():
    with TestClient(app.app) as client:
        response=client.get("/health")
    assert response.status_code==200
    assert response.json()["version"]=="6.0.18"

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
        "latest_version": "6.0.18",
        "update_available": True,
        "notes": "Updater test",
    })
    with TestClient(app.app) as client:
        response = client.get("/api/update/check")
    assert response.status_code == 200
    assert response.json()["update_available"] is True
    assert response.json()["latest_version"] == "6.0.18"

def test_update_routes_are_local_only():
    client = TestClient(app.app, client=("192.0.2.9", 1234))
    assert client.get("/api/update/check").status_code == 403
    assert client.post("/api/update/install").status_code == 403

def test_homepage_displays_installed_version():
    with TestClient(app.app) as client:
        response = client.get("/")
    assert response.status_code == 200
    assert "<title>LAZY 6.0.18</title>" in response.text
    assert "<h1>LAZY 6.0.18 <small>Development</small></h1>" in response.text
    assert "length>6" in response.text
    assert "height:calc(100dvh - 132px)" in response.text

def test_always_on_voice_waits_three_seconds_of_silence_before_sending_chat():
    with TestClient(app.app) as client:
        response = client.get("/")
    assert response.status_code == 200
    assert "const SPEECH_END_SILENCE_MS=3000" in response.text
    assert "Voice state / response timer:" in response.text
    assert 'id="alwaysVoiceCountdown"' in response.text
    assert "Listening · reply in 3…" in response.text
    assert "Processing your message…" in response.text
    assert "Speaking…" in response.text
    assert "Listening — speak when ready" in response.text
    assert "pendingSpeech.push(raw.trim())" in response.text
    assert "clearInterval(speechTimer)" in response.text
    assert "pendingSpeech.join(' ')" in response.text
    assert "queueSpeech(e.text)" in response.text
    assert "function setVoicePhase(phase)" in response.text
    assert "noteSpeechActivity()" in response.text
    assert "e.type==='speech_activity'" in response.text
    assert "noteSpeechActivity()" in response.text

def test_homepage_shows_preview_info_placeholder_without_broken_image():
    with TestClient(app.app) as client:
        response = client.get("/")
    assert response.status_code == 200
    assert 'id="screenPlaceholder"' in response.text
    assert 'class="info-icon"' in response.text
    assert "Desktop preview appears when refreshed." in response.text
    assert 'id="screen" class="screen" alt="Desktop screen preview" hidden' in response.text


def test_chat_returns_confirmable_desktop_task_candidate(monkeypatch):
    import json

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"message": {"content": json.dumps({
                "reply": "Would you like me to run that as a desktop task?",
                "desktop_task": "Open Notepad and type Hello.",
            })}}

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, json=None):
            assert json["format"] == "json"
            return FakeResponse()

    monkeypatch.setattr(app.httpx, "AsyncClient", lambda **kwargs: FakeClient())
    with TestClient(app.app) as client:
        response = client.post("/api/chat", json={"messages": [
            {"role": "user", "content": "Open Notepad and type Hello."}
        ]})
    assert response.status_code == 200
    assert response.json()["desktop_task"] == "Open Notepad and type Hello."
    assert isinstance(response.json()["approval_token"], str)
    assert len(response.json()["approval_token"]) >= 32
    assert response.json()["reply"].startswith("Would you like")


def test_chat_falls_back_to_conversation_when_model_does_not_return_json(monkeypatch):
    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"message": {"content": "Here is the answer to your question."}}

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, json=None):
            return FakeResponse()

    monkeypatch.setattr(app.httpx, "AsyncClient", lambda **kwargs: FakeClient())
    with TestClient(app.app) as client:
        response = client.post("/api/chat", json={"messages": [
            {"role": "user", "content": "What is a desktop task?"}
        ]})
    assert response.status_code == 200
    assert response.json()["reply"] == "Here is the answer to your question."
    assert response.json()["desktop_task"] is None
    assert response.json()["approval_token"] is None


def test_homepage_includes_voice_task_confirmation_handoff():
    with TestClient(app.app) as client:
        response = client.get("/")
    assert response.status_code == 200
    assert "Yes, run desktop task" in response.text
    assert "No, just chat" in response.text
    assert "pendingDesktopTask&&isYes(message)" in response.text
    assert "pendingDesktopTask&&isNo(message)" in response.text
    assert "await startApprovedTask(task,token)" in response.text
    assert "api('/api/agent/approval/cancel',{approval_token:token})" in response.text
    assert "api('/api/agent/start',{task,approval_token:token})" in response.text
    assert "await sendChat(task)" in response.text


def test_homepage_requires_confirmation_before_trimming_old_chat_context():
    with TestClient(app.app) as client:
        response = client.get("/")
    assert response.status_code == 200
    assert "function historyWithinLimits(messages)" in response.text
    assert "function prepareChatHistory(message)" in response.text
    assert "if(!confirm(" in response.text
    assert "older message(s) from the model context" in response.text
    assert "They will remain visible in the chat window" in response.text
    assert "let nextHistory=prepareChatHistory(message);if(!nextHistory)return 'history-clear-declined'" in response.text

def test_homepage_uses_full_width_desktop_layout_and_places_always_on_mic_above_columns():
    with TestClient(app.app) as client:
        response = client.get("/")
    assert response.status_code == 200
    html = response.text
    assert "width:100%;max-width:none" in html
    assert "grid-template-columns:minmax(0,1.15fr) minmax(340px,.85fr)" in html
    assert html.index('id="alwaysVoicePanel"') < html.index('<div class="layout">')
    assert "Always-on voice chat (local/offline, interruptible)" in html
    assert "#alwaysVoicePanel{grid-template-columns:1fr!important}" in html



def test_agent_start_rejects_missing_approval_token(monkeypatch):
    calls = []
    class FakeAgent:
        def start(self, task):
            calls.append(task)
            return {"state": "running"}
    monkeypatch.setattr(app, "agent", FakeAgent())
    with TestClient(app.app) as client:
        response = client.post("/api/agent/start", json={"task": "Open Notepad"})
    assert response.status_code == 403
    assert calls == []


def test_agent_start_consumes_exact_approval_once(monkeypatch):
    calls = []
    class FakeAgent:
        def start(self, task):
            calls.append(task)
            return {"state": "running"}
    monkeypatch.setattr(app, "agent", FakeAgent())
    token = app.issue_agent_approval("Open Notepad")
    with TestClient(app.app) as client:
        first = client.post("/api/agent/start", json={
            "task": "Open Notepad", "approval_token": token
        })
        second = client.post("/api/agent/start", json={
            "task": "Open Notepad", "approval_token": token
        })
    assert first.status_code == 200
    assert second.status_code == 403
    assert calls == ["Open Notepad"]


def test_agent_start_rejects_task_mismatch_and_consumes_token(monkeypatch):
    calls = []
    class FakeAgent:
        def start(self, task):
            calls.append(task)
            return {"state": "running"}
    monkeypatch.setattr(app, "agent", FakeAgent())
    token = app.issue_agent_approval("Open Notepad")
    with TestClient(app.app) as client:
        mismatch = client.post("/api/agent/start", json={
            "task": "Open Paint", "approval_token": token
        })
        replay = client.post("/api/agent/start", json={
            "task": "Open Notepad", "approval_token": token
        })
    assert mismatch.status_code == 403
    assert replay.status_code == 403
    assert calls == []


def test_agent_start_rejects_expired_approval(monkeypatch):
    calls = []
    class FakeAgent:
        def start(self, task):
            calls.append(task)
            return {"state": "running"}
    monkeypatch.setattr(app, "agent", FakeAgent())
    monkeypatch.setattr(app, "AGENT_APPROVAL_TTL_SECONDS", -1)
    token = app.issue_agent_approval("Open Notepad")
    with TestClient(app.app) as client:
        response = client.post("/api/agent/start", json={
            "task": "Open Notepad", "approval_token": token
        })
    assert response.status_code == 403
    assert calls == []


def test_declining_task_revokes_approval(monkeypatch):
    calls = []
    class FakeAgent:
        def start(self, task):
            calls.append(task)
            return {"state": "running"}
    monkeypatch.setattr(app, "agent", FakeAgent())
    token = app.issue_agent_approval("Open Notepad")
    with TestClient(app.app) as client:
        cancelled = client.post("/api/agent/approval/cancel", json={
            "approval_token": token
        })
        attempted = client.post("/api/agent/start", json={
            "task": "Open Notepad", "approval_token": token
        })
    assert cancelled.status_code == 200
    assert cancelled.json() == {"status": "cancelled"}
    assert attempted.status_code == 403
    assert calls == []


def test_new_chat_invalidates_previous_approval(monkeypatch):
    import json
    class FakeResponse:
        def raise_for_status(self): pass
        def json(self):
            return {"message": {"content": json.dumps({
                "reply": "Would you like me to run that as a desktop task?",
                "desktop_task": "Open Notepad",
            })}}
    class FakeClient:
        async def __aenter__(self): return self
        async def __aexit__(self, *args): return False
        async def post(self, url, json=None): return FakeResponse()
    monkeypatch.setattr(app.httpx, "AsyncClient", lambda **kwargs: FakeClient())
    with TestClient(app.app) as client:
        first = client.post("/api/chat", json={"messages": [
            {"role": "user", "content": "Open Notepad"}
        ]})
        old_token = first.json()["approval_token"]
        second = client.post("/api/chat", json={"messages": [
            {"role": "user", "content": "Open Paint"}
        ]})
        stale = client.post("/api/agent/start", json={
            "task": "Open Notepad", "approval_token": old_token
        })
    assert first.status_code == 200
    assert second.status_code == 200
    assert stale.status_code == 403
