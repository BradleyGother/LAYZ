from voice_engine import VoiceEngine


def test_voice_engine_starts_in_ready_state():
    engine = VoiceEngine()
    status = engine.status()
    assert status["state"] == "ready"
    assert status["transcript"] == ""


def test_voice_stop_is_safe_before_listening():
    engine = VoiceEngine()
    assert engine.stop_listening()["status"] == "stopped"
    assert engine.status()["state"] == "ready"
