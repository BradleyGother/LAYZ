from fastapi.testclient import TestClient

import app
from app import ContinuousVoiceListener


def test_continuous_listener_publishes_only_text_events():
    listener = ContinuousVoiceListener()
    listener._publish("hello there")
    result = listener.events()
    assert result["events"][0]["text"] == "hello there"
    assert "audio" not in result["events"][0]


def test_continuous_listener_event_cursor():
    listener = ContinuousVoiceListener()
    listener._publish("first phrase")
    first = listener.events()
    listener._publish("second phrase")
    later = listener.events(after=first["sequence"])
    assert [event["text"] for event in later["events"]] == ["second phrase"]


def test_always_on_voice_endpoints_are_local_only():
    client = TestClient(app.app, client=("192.0.2.9", 1234))
    assert client.post("/api/voice/always-on", json={"enabled": True}).status_code == 403
    assert client.get("/api/voice/always-on/events").status_code == 403


def test_always_on_voice_requires_boolean():
    with TestClient(app.app) as client:
        response = client.post("/api/voice/always-on", json={"enabled": "yes"})
    assert response.status_code == 422


def test_homepage_injects_voice_controls_and_command_handlers():
    with TestClient(app.app) as client:
        response = client.get("/")
    assert response.status_code == 200
    assert 'id="alwaysVoiceToggle"' in response.text
    assert "copy task diagnostics" in response.text
    assert "finishDictation()" in response.text
    assert "checkUpdates()" in response.text
    assert "installUpdate()" in response.text
    assert "sendChat(raw)" in response.text


def test_continuous_voice_module_does_not_configure_audio_file_storage():
    import inspect
    source = inspect.getsource(app.ContinuousVoiceListener)
    assert "RawInputStream" in source
    assert "open(" not in source
    assert "write(" not in source



def test_voice_paste_endpoint_uses_approved_local_shortcut(monkeypatch):
    calls = []
    monkeypatch.setattr(app, "execute_action", lambda action: calls.append(action) or {"status": "shortcut_pressed"})
    with TestClient(app.app) as client:
        response = client.post("/api/voice/paste")
    assert response.status_code == 200
    assert calls == [{"type": "hotkey", "text": "ctrl+v"}]


def test_voice_paste_endpoint_is_local_only():
    client = TestClient(app.app, client=("192.0.2.9", 1234))
    assert client.post("/api/voice/paste").status_code == 403


def test_homepage_voice_controls_cover_all_primary_buttons():
    with TestClient(app.app) as client:
        body = client.get("/").text
    for phrase in ("start recording", "stop recording", "cancel recording", "run task",
                   "stop task", "refresh screen preview", "expand task diagnostics",
                   "copy task diagnostics", "check for updates", "install update and restart",
                   "paste clipboard", "voice replies"):
        assert phrase in body



def test_voice_copy_endpoint_uses_local_windows_clipboard(monkeypatch):
    calls = []
    monkeypatch.setattr(app, "copy_text_to_clipboard", lambda value: calls.append(value) or {"status": "copied"})
    with TestClient(app.app) as client:
        response = client.post("/api/voice/copy", json={"text": "diagnostic contents"})
    assert response.status_code == 200
    assert response.json() == {"status": "copied"}
    assert calls == ["diagnostic contents"]


def test_voice_copy_endpoint_is_local_only():
    client = TestClient(app.app, client=("192.0.2.9", 1234))
    assert client.post("/api/voice/copy", json={"text": "private"}).status_code == 403


def test_voice_copy_endpoint_rejects_invalid_text(monkeypatch):
    with TestClient(app.app) as client:
        response = client.post("/api/voice/copy", json={"text": 123})
    assert response.status_code == 503


def test_always_on_voice_waits_three_seconds_of_silence_before_sending_chat():
    with TestClient(app.app) as client:
        body = client.get("/").text
    assert "const VOICE_TURN_END_DELAY_MS=3000" in body
    assert "function queueSpeech(raw)" in body
    assert "clearTimeout(responseTimer)" in body
    assert "pendingSpeech=pendingSpeech?pendingSpeech+' '+phrase:phrase" in body
    assert "queueSpeech(e.text)" in body
    assert "await command(e.text)" not in body
