from fastapi.testclient import TestClient
import app

def test_health():
    with TestClient(app.app) as client:
        response=client.get("/health")
    assert response.status_code==200
    assert response.json()["version"]=="6.0.21"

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
        "latest_version": "6.0.21",
        "update_available": True,
        "notes": "Updater test",
    })
    with TestClient(app.app) as client:
        response = client.get("/api/update/check")
    assert response.status_code == 200
    assert response.json()["update_available"] is True
    assert response.json()["latest_version"] == "6.0.21"

def test_update_routes_are_local_only():
    client = TestClient(app.app, client=("192.0.2.9", 1234))
    assert client.get("/api/update/check").status_code == 403
    assert client.post("/api/update/install").status_code == 403

def test_homepage_displays_installed_version():
    with TestClient(app.app) as client:
        response = client.get("/")
    assert response.status_code == 200
    assert "<title>LAZY 6.0.21</title>" in response.text
    assert "<h1>LAZY 6.0.21 <small>Development</small></h1>" in response.text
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
    assert isinstance(response.json()["confirmation_id"], str)
    assert len(response.json()["confirmation_id"]) >= 32
    assert "approval_token" not in response.json()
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
    assert response.json()["confirmation_id"] is None


def test_homepage_includes_voice_task_confirmation_handoff():
    with TestClient(app.app) as client:
        response = client.get("/")
    assert response.status_code == 200
    assert "Yes, run desktop task" in response.text
    assert "No, just chat" in response.text
    assert "pendingDesktopTask&&isYes(message)" in response.text
    assert "pendingDesktopTask&&isNo(message)" in response.text
    assert "api('/api/agent/approval/confirm',{confirmation_id:confirmationId})" in response.text
    assert "api('/api/agent/approval/cancel',{confirmation_id:confirmationId})" in response.text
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
    assert "let previousHistory=[...chatHistory],nextHistory=prepareChatHistory(message);if(!nextHistory)return 'history-clear-declined'" in response.text

def test_homepage_uses_full_width_desktop_layout_and_places_always_on_mic_above_columns():
    with TestClient(app.app) as client:
        response = client.get("/")
    assert response.status_code == 200
    html = response.text
    assert "width:100%;max-width:none" in html
    assert "grid-template-columns:minmax(0,1.15fr) minmax(340px,.85fr)" in html
    assert html.index('id="alwaysVoicePanel"') < html.index('<div class="layout">')
    assert "<strong>Always-on voice chat</strong>" in html
    assert 'id="echoCancellationToggle"' in html
    assert 'id="noiseSuppressionToggle"' in html
    assert 'id="alwaysVoicePanel" style="display:grid;grid-template-columns:1fr;align-items:start;gap:8px 0' in html
    assert "#alwaysVoicePanel .lazy-switch{display:grid;grid-template-columns:180px minmax(0,1fr)" in html
    assert "@media(max-width:640px)" in html
    assert "#alwaysVoicePanel{grid-template-columns:1fr!important}" in html
    assert html.index("Voice commands:") < html.index("Voice state / response timer:")




def test_agent_start_rejects_missing_approval_token(monkeypatch):
    calls = []
    class FakeAgent:
        def start(self, task):
            calls.append(task)
            return {"state": "running"}
        def stop(self):
            return {"state": "idle"}
    monkeypatch.setattr(app, "agent", FakeAgent())
    with TestClient(app.app) as client:
        response = client.post("/api/agent/start", json={"task": "Open Notepad"})
    assert response.status_code == 403
    assert calls == []


def test_confirmation_must_be_explicitly_exchanged_for_one_time_start_token(monkeypatch):
    calls = []
    class FakeAgent:
        def start(self, task):
            calls.append(task)
            return {"state": "running"}
        def stop(self):
            return {"state": "idle"}
    monkeypatch.setattr(app, "agent", FakeAgent())
    confirmation_id = app.issue_agent_confirmation("Open Notepad")
    with TestClient(app.app) as client:
        approved = client.post("/api/agent/approval/confirm", json={
            "confirmation_id": confirmation_id
        })
        token = approved.json()["approval_token"]
        first = client.post("/api/agent/start", json={
            "task": "Open Notepad", "approval_token": token
        })
        second = client.post("/api/agent/start", json={
            "task": "Open Notepad", "approval_token": token
        })
    assert approved.status_code == 200
    assert first.status_code == 200
    assert second.status_code == 403
    assert calls == ["Open Notepad"]


def test_agent_start_rejects_task_mismatch_and_consumes_token(monkeypatch):
    calls = []
    class FakeAgent:
        def start(self, task):
            calls.append(task)
            return {"state": "running"}
        def stop(self):
            return {"state": "idle"}
    monkeypatch.setattr(app, "agent", FakeAgent())
    confirmation_id = app.issue_agent_confirmation("Open Notepad")
    with TestClient(app.app) as client:
        token = client.post("/api/agent/approval/confirm", json={
            "confirmation_id": confirmation_id
        }).json()["approval_token"]
        mismatch = client.post("/api/agent/start", json={
            "task": "Open Paint", "approval_token": token
        })
        replay = client.post("/api/agent/start", json={
            "task": "Open Notepad", "approval_token": token
        })
    assert mismatch.status_code == 403
    assert replay.status_code == 403
    assert calls == []


def test_agent_start_rejects_expired_execution_token(monkeypatch):
    calls = []
    class FakeAgent:
        def start(self, task):
            calls.append(task)
            return {"state": "running"}
        def stop(self):
            return {"state": "idle"}
    monkeypatch.setattr(app, "agent", FakeAgent())
    confirmation_id = app.issue_agent_confirmation("Open Notepad")
    with TestClient(app.app) as client:
        token = client.post("/api/agent/approval/confirm", json={
            "confirmation_id": confirmation_id
        }).json()["approval_token"]
        monkeypatch.setattr(app.time, "monotonic", lambda: 10**12)
        response = client.post("/api/agent/start", json={
            "task": "Open Notepad", "approval_token": token
        })
    assert response.status_code == 403
    assert calls == []


def test_declining_task_revokes_confirmation(monkeypatch):
    calls = []
    class FakeAgent:
        def start(self, task):
            calls.append(task)
            return {"state": "running"}
        def stop(self):
            return {"state": "idle"}
    monkeypatch.setattr(app, "agent", FakeAgent())
    confirmation_id = app.issue_agent_confirmation("Open Notepad")
    with TestClient(app.app) as client:
        cancelled = client.post("/api/agent/approval/cancel", json={
            "confirmation_id": confirmation_id
        })
        attempted = client.post("/api/agent/approval/confirm", json={
            "confirmation_id": confirmation_id
        })
    assert cancelled.status_code == 200
    assert cancelled.json() == {"status": "cancelled"}
    assert attempted.status_code == 403
    assert calls == []


def test_new_chat_invalidates_previous_confirmation(monkeypatch):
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
        old_confirmation = first.json()["confirmation_id"]
        second = client.post("/api/chat", json={"messages": [
            {"role": "user", "content": "Open Paint"}
        ]})
        stale = client.post("/api/agent/approval/confirm", json={
            "confirmation_id": old_confirmation
        })
    assert first.status_code == 200
    assert second.status_code == 200
    assert stale.status_code == 403


def test_chat_composer_send_button_and_enter_preserve_text_on_failure():
    with TestClient(app.app) as client:
        response = client.get("/")
    assert response.status_code == 200
    html = response.text
    assert 'id="sendChatButton" type="button"' in html
    assert "document.getElementById('sendChatButton').addEventListener('click',()=>sendChat())" in html
    assert "if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();sendChat()}" in html
    assert "if(fromInput)input.value=message" in html
    assert "chatHistory=previousHistory" in html
    assert "if(fromInput)input.value='';if(voiceReplies)" in html
    send_handler = html.split("async function sendChat(text)", 1)[1].split("document.getElementById('chatInput').addEventListener", 1)[0]
    assert "speechTimer" not in send_handler
    assert "pendingSpeech" not in send_handler
    assert "countdown" not in send_handler



def test_chat_exposes_local_ollama_http_error_details(monkeypatch):
    request = app.httpx.Request("POST", app.OLLAMA_URL + "/api/chat")
    upstream = app.httpx.Response(
        503,
        text="model runner unavailable: model is still loading",
        request=request,
    )

    class FakeResponse:
        def raise_for_status(self):
            raise app.httpx.HTTPStatusError(
                "upstream service unavailable",
                request=request,
                response=upstream,
            )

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
            {"role": "user", "content": "Hello"}
        ]})

    assert response.status_code == 503
    assert "HTTP 503" in response.json()["detail"]
    assert app.CHAT_MODEL in response.json()["detail"]
    assert "model runner unavailable: model is still loading" in response.json()["detail"]


def test_chat_explains_when_local_ollama_cannot_be_reached(monkeypatch):
    request = app.httpx.Request("POST", app.OLLAMA_URL + "/api/chat")

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, json=None):
            raise app.httpx.ConnectError("connection refused", request=request)

    monkeypatch.setattr(app.httpx, "AsyncClient", lambda **kwargs: FakeClient())
    with TestClient(app.app) as client:
        response = client.post("/api/chat", json={"messages": [
            {"role": "user", "content": "Hello"}
        ]})

    assert response.status_code == 503
    assert "cannot connect to local Ollama" in response.json()["detail"]
    assert app.OLLAMA_URL in response.json()["detail"]



def test_every_visible_button_has_a_handler_or_explicit_disabled_state():
    """Audit the full page's static and dynamically-created button controls."""
    with TestClient(app.app) as client:
        response = client.get("/")
    assert response.status_code == 200
    html = response.text

    # Static controls: each must have a click handler wired in the page script.
    assert 'id="checkUpdates"' in html
    assert "addEventListener('click',checkUpdates)" in html
    assert 'id="installUpdate"' in html
    assert "addEventListener('click',installUpdate)" in html
    assert 'id="sendChatButton"' in html
    assert "addEventListener('click',()=>sendChat())" in html

    for label, handler in (
        ("Start microphone", "listen()"),
        ("Finish speaking", "finishDictation()"),
        ("Cancel recording", "cancelDictation()"),
        ("Voice replies: on", "toggleSpeech()"),
        ("Start task", "start()"),
        ("STOP", "stop()"),
        ("Refresh screen preview", "refresh()"),
    ):
        assert label in html
        assert f'onclick="{handler}"' in html

    # Message action buttons are created dynamically and must remain wired.
    assert "b.onclick=()=>{document.getElementById('task').value=content" in html
    assert "yes.onclick=()=>confirmDesktopTask(true)" in html
    assert "no.onclick=()=>confirmDesktopTask(false)" in html

    # Keyboard submission is the second supported chat-send route.
    assert "if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();sendChat()}" in html


def test_every_ui_service_call_has_a_registered_local_api_route():
    """Catch UI-to-backend route drift before a release is packaged."""
    import re

    with TestClient(app.app) as client:
        html = client.get("/").text
    called = set(re.findall(r"""(?:api|post|fetch|sendBeacon)\(['"](/api/[^'"]+)['"]""", html))
    called = {path.split("?", 1)[0] for path in called}
    # OpenAPI includes routes added through APIRouter, even when the
    # application also wraps or injects route groups.
    registered = set(app.app.openapi().get("paths", {}))
    assert called, "No API calls were discovered in the UI"
    assert called <= registered, f"UI calls missing backend routes: {sorted(called - registered)}"
