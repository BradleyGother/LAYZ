from pathlib import Path

import voice_engine


def _make_model(path: Path):
    (path / "am").mkdir(parents=True)
    (path / "conf").mkdir()
    (path / "am" / "final.mdl").write_bytes(b"model")
    (path / "conf" / "mfcc.conf").write_text("sample")


def test_intermediate_model_is_preferred_over_small(tmp_path, monkeypatch):
    preferred = tmp_path / "vosk-model-en-us-0.22-lgraph"
    small = tmp_path / "vosk-model-small-en-us-0.15"
    _make_model(preferred)
    _make_model(small)
    monkeypatch.setattr(voice_engine, "PREFERRED_MODEL", preferred)
    monkeypatch.setattr(voice_engine, "SMALL_MODEL", small)
    monkeypatch.delenv("VOSK_MODEL_PATH", raising=False)
    assert voice_engine.resolve_model_path() == preferred


def test_small_model_is_used_when_intermediate_is_missing(tmp_path, monkeypatch):
    small = tmp_path / "vosk-model-small-en-us-0.15"
    _make_model(small)
    monkeypatch.setattr(voice_engine, "PREFERRED_MODEL", tmp_path / "missing")
    monkeypatch.setattr(voice_engine, "SMALL_MODEL", small)
    monkeypatch.delenv("VOSK_MODEL_PATH", raising=False)
    assert voice_engine.resolve_model_path() == small


def test_explicit_model_path_is_respected_and_not_silently_replaced(tmp_path, monkeypatch):
    small = tmp_path / "vosk-model-small-en-us-0.15"
    _make_model(small)
    monkeypatch.setattr(voice_engine, "SMALL_MODEL", small)
    monkeypatch.setenv("VOSK_MODEL_PATH", str(tmp_path / "missing-custom-model"))
    assert voice_engine.resolve_model_path() is None


def test_invalid_model_directories_are_rejected(tmp_path, monkeypatch):
    invalid = tmp_path / "invalid"
    invalid.mkdir()
    monkeypatch.setattr(voice_engine, "PREFERRED_MODEL", invalid)
    monkeypatch.setattr(voice_engine, "SMALL_MODEL", tmp_path / "also-missing")
    monkeypatch.delenv("VOSK_MODEL_PATH", raising=False)
    assert voice_engine.resolve_model_path() is None


def test_vosk_model_is_loaded_once_and_cached(monkeypatch, tmp_path):
    import sys
    import types

    calls = []

    class FakeModel:
        def __init__(self, path):
            calls.append(path)

    monkeypatch.setitem(sys.modules, "vosk", types.SimpleNamespace(Model=FakeModel))
    engine = voice_engine.VoiceEngine()
    first = engine._get_model(tmp_path)
    second = engine._get_model(tmp_path)
    assert first is second
    assert calls == [str(tmp_path)]


def test_changing_model_path_reloads_cached_model(monkeypatch, tmp_path):
    import sys
    import types

    calls = []

    class FakeModel:
        def __init__(self, path):
            calls.append(path)

    monkeypatch.setitem(sys.modules, "vosk", types.SimpleNamespace(Model=FakeModel))
    engine = voice_engine.VoiceEngine()
    engine._get_model(tmp_path / "one")
    engine._get_model(tmp_path / "two")
    assert calls == [str(tmp_path / "one"), str(tmp_path / "two")]


def test_phrase_collection_and_stop_command_remain_local():
    calls = []
    engine = voice_engine.VoiceEngine(on_stop=lambda: calls.append("stop"))
    parts = []
    engine._handle_phrase(parts, "hello there")
    engine._handle_phrase(parts, "stop task")
    assert parts == ["hello there", "stop task"]
    assert calls == ["stop"]
    assert engine._stop.is_set()


def test_always_on_listener_keeps_partial_speech_without_force_finalising():
    from app import ContinuousVoiceListener

    class PartialRecognizer:
        def __init__(self):
            self.finalized = False

        def AcceptWaveform(self, chunk):
            return False

        def PartialResult(self):
            return '{"partial":"hello there"}'

        def Result(self):
            raise AssertionError("Result must not be requested for a partial phrase")

        def FinalResult(self):
            self.finalized = True
            raise AssertionError("Partial speech must not be force-finalized")

    accepted, partial = ContinuousVoiceListener._process_audio_chunk(
        PartialRecognizer(), b"speech"
    )
    assert accepted is False
    assert partial == "hello there"


def test_always_on_listener_publishes_speech_activity_events():
    from app import ContinuousVoiceListener

    listener = ContinuousVoiceListener()
    listener._publish_activity()
    event = listener.events_buffer[-1]
    assert event["type"] == "speech_activity"
    assert "text" not in event
