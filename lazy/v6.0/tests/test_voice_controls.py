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
    assert "LocalVoiceAudioPipeline" in source
    assert "pipeline.read_pcm" in source
    assert "RawInputStream" not in source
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



def test_first_user_partial_interrupts_local_tts_and_publishes_barge_in():
    calls = []

    class FakeVoice:
        def is_speaking(self):
            return True

        def stop_speaking(self, preserve_remainder=True):
            calls.append(preserve_remainder)
            return True

    listener = ContinuousVoiceListener(voice=FakeVoice())
    assert listener._handle_partial_speech() is True
    event = listener.events_buffer[-1]
    assert event["type"] == "barge_in"
    assert "text" not in event
    assert calls == [True]


def test_background_or_non_tts_speech_activity_does_not_stop_voice():
    calls = []

    class FakeVoice:
        def is_speaking(self):
            return False

        def stop_speaking(self, **_kwargs):
            calls.append("stop")

    listener = ContinuousVoiceListener(voice=FakeVoice())
    assert listener._handle_partial_speech() is False
    assert listener.events_buffer[-1]["type"] == "speech_activity"
    assert calls == []


def test_always_on_voice_ui_supports_barge_in_continue_and_quiet_commands():
    with TestClient(app.app) as client:
        body = client.get("/").text
    assert "interruptible" in body
    assert "Talk over LAZY to interrupt him" in body
    assert "up to 0.5 seconds for AEC capture and 120 ms of cleaned audio" in body
    assert "No audio cache files are written" in body
    assert "continue|carry on|go on|keep going" in body
    assert "stop|stop talking|stop speaking|be quiet|stay quiet" in body
    assert "You interrupted LAZY. Listening to you" in body


def test_voice_continue_endpoint_uses_only_the_saved_text_remainder(monkeypatch):
    class FakeVoice:
        def __init__(self):
            self.remainder = "the unspoken part of the answer"
            self.spoken = []

        def take_interrupted_remainder(self):
            value = self.remainder
            self.remainder = None
            return value

        def speak(self, text):
            self.spoken.append(text)

        def shutdown(self):
            pass

    fake = FakeVoice()
    monkeypatch.setattr(app, "voice", fake)
    with TestClient(app.app) as client:
        response = client.post("/api/voice/continue")
    assert response.status_code == 200
    assert response.json() == {"status": "spoken"}
    assert fake.spoken == ["the unspoken part of the answer"]


def test_voice_continue_endpoint_reports_when_no_remainder_exists(monkeypatch):
    class FakeVoice:
        def take_interrupted_remainder(self):
            return None

        def shutdown(self):
            pass

    monkeypatch.setattr(app, "voice", FakeVoice())
    with TestClient(app.app) as client:
        response = client.post("/api/voice/continue")
    assert response.status_code == 200
    assert response.json() == {"status": "nothing_to_continue"}


def test_voice_discard_interrupted_endpoint_clears_speech_and_remainder(monkeypatch):
    calls = []

    class FakeVoice:
        def stop_speaking(self, preserve_remainder=False):
            calls.append(("stop", preserve_remainder))

        def discard_interrupted_remainder(self):
            calls.append(("discard",))

        def shutdown(self):
            pass

    monkeypatch.setattr(app, "voice", FakeVoice())
    with TestClient(app.app) as client:
        response = client.post("/api/voice/discard-interrupted")
    assert response.status_code == 200
    assert response.json() == {"status": "cleared"}
    assert calls == [("stop", False), ("discard",)]



def test_countdown_tracks_ongoing_speech_even_before_final_transcript():
    with TestClient(app.app) as client:
        body = client.get("/").text
    assert "function noteSpeechActivity(){armSpeechTimer()}" in body
    assert "if(!speechTimer)armSpeechTimer()" in body
    source = __import__("inspect").getsource(ContinuousVoiceListener)
    assert "now - last_activity_publish >= 0.35" in source


def test_barge_in_filter_rejects_short_tts_echo_fragments():
    assert ContinuousVoiceListener._is_credible_barge_in("the") is False
    assert ContinuousVoiceListener._is_credible_barge_in("the the the") is False
    assert ContinuousVoiceListener._is_credible_barge_in("uh um") is False


def test_barge_in_filter_accepts_natural_user_speech_and_short_controls():
    assert ContinuousVoiceListener._is_credible_barge_in("hello") is True
    assert ContinuousVoiceListener._is_credible_barge_in("I need help") is True
    assert ContinuousVoiceListener._is_credible_barge_in("stop") is True


def test_voice_audio_settings_are_independent_and_saved_while_off():
    listener = ContinuousVoiceListener()
    result = listener.configure_audio(False, True)
    assert result["aec_enabled"] is False
    assert result["noise_suppression_enabled"] is True
    assert result["state"] == "off"
    assert "next time" in result["message"]


def test_voice_audio_settings_endpoint_round_trips_both_switches():
    with TestClient(app.app) as client:
        initial = client.get("/api/voice/settings")
        assert initial.status_code == 200
        assert initial.json()["aec_enabled"] is True
        assert initial.json()["noise_suppression_enabled"] is True

        response = client.post("/api/voice/settings", json={
            "aec_enabled": False,
            "noise_suppression_enabled": True,
        })
        assert response.status_code == 200
        assert response.json()["aec_enabled"] is False
        assert response.json()["noise_suppression_enabled"] is True

        saved = client.get("/api/voice/settings")
        assert saved.json()["aec_enabled"] is False
        assert saved.json()["noise_suppression_enabled"] is True


def test_voice_audio_settings_require_two_booleans():
    with TestClient(app.app) as client:
        response = client.post("/api/voice/settings", json={
            "aec_enabled": "off",
            "noise_suppression_enabled": True,
        })
    assert response.status_code == 422


def test_voice_audio_settings_endpoint_is_local_only():
    client = TestClient(app.app, client=("192.0.2.9", 1234))
    assert client.get("/api/voice/settings").status_code == 403
    assert client.post("/api/voice/settings", json={
        "aec_enabled": False,
        "noise_suppression_enabled": False,
    }).status_code == 403


def test_homepage_displays_three_accessible_slider_switches():
    with TestClient(app.app) as client:
        body = client.get("/").text
    assert 'id="alwaysVoiceToggle"' in body
    assert 'id="echoCancellationToggle"' in body
    assert 'id="noiseSuppressionToggle"' in body
    assert 'role="switch"' in body
    assert "lazy-track" in body
    assert "saveAudioSettings" in body
    assert "direct microphone (no filtering)" in __import__("inspect").getsource(
        ContinuousVoiceListener.start
    )
