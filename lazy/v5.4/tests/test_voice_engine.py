import json
import sys
import types

from voice_engine import VoiceEngine


def test_voice_engine_starts_in_ready_state():
    engine = VoiceEngine()
    status = engine.status()
    assert status["state"] == "ready"
    assert status["transcript"] == ""


def test_voice_stop_is_safe_before_listening():
    engine = VoiceEngine()
    result = engine.stop_listening()
    assert result["status"] == "stopped"
    assert result["state"] == "ready"


def test_worker_keeps_final_partial_transcript_when_stopped(monkeypatch):
    engine = VoiceEngine()

    class FakeRecognizer:
        def __init__(self, model, sample_rate):
            pass

        def AcceptWaveform(self, data):
            # Simulate the user pressing Stop after audio arrives but before
            # Vosk has emitted a complete phrase.
            engine._stop.set()
            return False

        def Result(self):
            return json.dumps({"text": ""})

        def FinalResult(self):
            return json.dumps({"text": "please open notepad"})

    class FakeModel:
        def __init__(self, path):
            pass

    class FakeInputStream:
        def __init__(self, **kwargs):
            self.callback = kwargs["callback"]

        def __enter__(self):
            self.callback(b"sample audio", 1, None, None)
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

    fake_sd = types.ModuleType("sounddevice")
    fake_sd.RawInputStream = FakeInputStream
    fake_vosk = types.ModuleType("vosk")
    fake_vosk.KaldiRecognizer = FakeRecognizer
    fake_vosk.Model = FakeModel
    monkeypatch.setitem(sys.modules, "sounddevice", fake_sd)
    monkeypatch.setitem(sys.modules, "vosk", fake_vosk)

    engine._listen_worker()

    status = engine.status()
    assert status["state"] == "recognized"
    assert status["transcript"] == "please open notepad"
