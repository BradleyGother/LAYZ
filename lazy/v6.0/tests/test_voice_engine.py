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


def test_tts_can_be_interrupted_and_retains_only_unspoken_text_on_owner_thread(monkeypatch):
    import sys
    import threading
    import time
    import types

    class FakeSpeechEngine:
        def __init__(self):
            self.callbacks = {}
            self.started = threading.Event()
            self.busy = False
            self.owner_thread = None
            self.stop_thread = None
            self.loop_thread = None

        def setProperty(self, *_args):
            pass

        def connect(self, name, callback):
            self.callbacks[name] = callback

        def startLoop(self, useDriverLoop=True):
            assert useDriverLoop is False
            self.loop_thread = threading.get_ident()

        def say(self, _text):
            self.owner_thread = threading.get_ident()
            self.busy = True

        def isBusy(self):
            return self.busy

        def iterate(self):
            assert threading.get_ident() == self.owner_thread
            if not self.started.is_set():
                self.callbacks["started-word"](name="world", location=6, length=5)
                self.started.set()
            time.sleep(0.005)

        def stop(self):
            # The COM-backed SAPI5 engine must only be stopped by its owner.
            self.stop_thread = threading.get_ident()
            self.busy = False

        def endLoop(self):
            assert threading.get_ident() == self.owner_thread

    fake = FakeSpeechEngine()
    monkeypatch.setitem(sys.modules, "pyttsx3", types.SimpleNamespace(init=lambda: fake))
    engine = voice_engine.VoiceEngine()
    worker = threading.Thread(target=engine.speak, args=("Hello world from LAZY",))
    worker.start()

    assert fake.started.wait(1.0)
    assert engine.is_speaking() is True
    assert engine.stop_speaking(preserve_remainder=True) is True
    worker.join(timeout=2.0)

    assert not worker.is_alive()
    assert fake.owner_thread == worker.ident
    assert fake.stop_thread == worker.ident
    assert fake.stop_thread != threading.get_ident()
    assert engine.is_speaking() is False
    assert engine.take_interrupted_remainder() == "world from LAZY"
    assert engine.take_interrupted_remainder() is None

def test_stopping_voice_without_continue_discards_remainder():
    engine = voice_engine.VoiceEngine()
    engine._interrupted_remainder = "unspoken words"
    assert engine.stop_speaking(preserve_remainder=False) is False
    assert engine.take_interrupted_remainder() is None


def test_dependency_plan_rejects_replacement_of_existing_audio_packages():
    plan = {
        "install": [
            {"metadata": {"name": "sounddevice", "version": "0.5.7"}},
            {"metadata": {"name": "voice-denoisers", "version": "0.3.0"}},
        ]
    }
    installed = {"sounddevice": "0.5.6"}
    assert voice_engine._planned_package_replacements(plan, installed) == [
        "sounddevice 0.5.6 -> 0.5.7"
    ]


def test_local_audio_pipeline_uses_only_bounded_cleaned_frames(monkeypatch):
    import sys
    import types
    import numpy as np

    created = {}

    class FakeOutputStream:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            self.stopped = False
            self.closed = False

        def start(self):
            self.kwargs["callback"](np.ones((16, self.kwargs["channels"]), dtype=np.float32),
                                    16, None, None)

        def stop(self):
            self.stopped = True

        def close(self):
            self.closed = True

    class FakeResampler:
        def __init__(self, *_args, **_kwargs):
            pass

        def resample_chunk(self, samples, last=False):
            return samples[::3].astype(np.float32)

    class FakeHush:
        def __init__(self):
            self.closed = False

        def push(self, samples):
            return samples

        def close(self):
            self.closed = True

    class FakeAecCapture:
        def __init__(self, config, *, on_frame, output_dir, console_diagnostics):
            created["config"] = config
            created["output_dir"] = output_dir
            created["console_diagnostics"] = console_diagnostics
            created["callback"] = on_frame
            self.running = False

        def start(self):
            self.running = True
            # The callback receives raw/reference fields too, but the pipeline
            # is expected to retain only microphone_clean.
            self._frame = types.SimpleNamespace(
                microphone_clean=tuple([0.25] * 960),
                microphone_raw=tuple([0.75] * 960),
                reference=tuple([0.5] * 960),
            )
            created["callback"](self._frame)

        def status(self):
            return types.SimpleNamespace(
                running=self.running, error=None,
                reference_error=None, microphone_error=None,
            )

        def stop(self):
            self.running = False

    fake_sd = types.SimpleNamespace(
        OutputStream=FakeOutputStream,
        query_devices=lambda **_kwargs: {"max_output_channels": 2},
    )
    fake_soxr = types.SimpleNamespace(ResampleStream=FakeResampler)
    fake_denoise = types.SimpleNamespace(Hush=FakeHush)
    fake_echoff = types.SimpleNamespace(
        AecCapture=FakeAecCapture,
        AecConfig=lambda **kwargs: types.SimpleNamespace(**kwargs),
    )

    monkeypatch.setattr(voice_engine, "ensure_local_audio_dependencies",
                        lambda: {"status": "ready", "installed": 0})
    monkeypatch.setitem(sys.modules, "sounddevice", fake_sd)
    monkeypatch.setitem(sys.modules, "soxr", fake_soxr)
    monkeypatch.setitem(sys.modules, "denoise_rs", fake_denoise)
    monkeypatch.setitem(sys.modules, "echoff", fake_echoff)

    pipeline = voice_engine.LocalVoiceAudioPipeline(output_queue_frames=2)
    pipeline.start()
    assert created["output_dir"] is None
    assert created["console_diagnostics"] is False
    assert created["config"].queue_fatal_s == 0.5
    assert pipeline.status()["max_queued_clean_audio_ms"] == 40

    # Queue contains only cleaned microphone values, not the whole AEC frame.
    queued = pipeline._frames.get_nowait()
    assert isinstance(queued, tuple)
    assert len(queued) == 960
    assert set(queued) == {0.25}

    created["callback"](types.SimpleNamespace(
        microphone_clean=tuple([0.5] * 960),
        microphone_raw=tuple([0.9] * 960),
        reference=tuple([0.8] * 960),
    ))
    pcm = pipeline.read_pcm(timeout=0.1)
    assert pcm is not None
    assert len(pcm) == 320 * 2
    assert pipeline.status()["records_to_disk"] is False

    pipeline.close()
    assert pipeline.status()["running"] is False
    assert pipeline.status()["queued_clean_frames"] == 0


def test_local_audio_pipeline_drops_oldest_frame_when_queue_is_full():
    from types import SimpleNamespace

    pipeline = voice_engine.LocalVoiceAudioPipeline(output_queue_frames=2)
    pipeline._on_aec_frame(SimpleNamespace(microphone_clean=[0.1]))
    pipeline._on_aec_frame(SimpleNamespace(microphone_clean=[0.2]))
    pipeline._on_aec_frame(SimpleNamespace(microphone_clean=[0.3]))

    assert pipeline._frames.qsize() == 2
    assert pipeline._frames.get_nowait() == (0.2,)
    assert pipeline._frames.get_nowait() == (0.3,)
    assert pipeline.dropped_clean_frames == 1


def test_real_local_aec_hush_and_resampler_packages_load_and_process_cpu_audio():
    import numpy as np
    import pyaudiowpatch
    import soxr
    from denoise_rs import Hush
    from echoff import AecCapture, AecConfig
    from livekit.rtc.apm import AudioProcessingModule

    assert pyaudiowpatch is not None
    assert AecCapture is not None
    assert AudioProcessingModule is not None

    config = AecConfig(
        sample_rate=48_000,
        channels=1,
        block_duration_s=0.020,
        queue_fatal_s=0.5,
    )
    assert config.block_samples == 960

    resampler = soxr.ResampleStream(48_000, 16_000, 1, dtype="float32")
    converted = [
        resampler.resample_chunk(np.zeros(960, dtype=np.float32), last=False)
        for _ in range(10)
    ]
    nonempty = [chunk for chunk in converted if chunk.size]
    assert nonempty
    at_16k = np.concatenate(nonempty)
    assert at_16k.dtype == np.float32
    assert at_16k.ndim == 1

    denoiser = Hush()
    try:
        assert denoiser.sample_rate == 16_000
        input_frame = np.zeros(denoiser.frame_length * 4, dtype=np.float32)
        cleaned = denoiser.push(input_frame)
        assert cleaned.dtype == np.float32
        assert cleaned.ndim == 1
    finally:
        # Discard the model's short pending frame state; never write a recording.
        denoiser.close()


def test_local_audio_pipeline_supports_unfiltered_direct_microphone_mode(monkeypatch):
    import sys
    import types
    import numpy as np

    created = {}

    class FakeInputStream:
        def __init__(self, **kwargs):
            created["input_kwargs"] = kwargs
            self.stopped = False
            self.closed = False

        def start(self):
            self.kwargs["callback"](
                np.ones((960, 1), dtype=np.float32) * 0.2, 960, None, None
            )

        @property
        def kwargs(self):
            return created["input_kwargs"]

        def stop(self):
            self.stopped = True

        def close(self):
            self.closed = True

    class FakeResampler:
        def __init__(self, *_args, **_kwargs):
            pass

        def resample_chunk(self, samples, last=False):
            return samples[::3].astype(np.float32)

    monkeypatch.setattr(
        voice_engine, "ensure_local_audio_dependencies",
        lambda: {"status": "ready", "installed": 0},
    )
    monkeypatch.setitem(sys.modules, "sounddevice", types.SimpleNamespace(InputStream=FakeInputStream))
    monkeypatch.setitem(sys.modules, "soxr", types.SimpleNamespace(ResampleStream=FakeResampler))

    pipeline = voice_engine.LocalVoiceAudioPipeline(
        aec_enabled=False, noise_suppression_enabled=False
    )
    pipeline.start()
    assert created["input_kwargs"]["samplerate"] == 48_000
    assert pipeline._capture is None
    assert pipeline._keepalive is None
    assert pipeline._denoiser is None
    assert pipeline.status()["input_mode"] == "direct_microphone"
    assert pipeline.status()["aec_enabled"] is False
    assert pipeline.status()["noise_suppression_enabled"] is False

    pcm = pipeline.read_pcm(timeout=0.1)
    assert pcm is not None
    assert len(pcm) == 320 * 2
    pipeline.close()
    assert pipeline.status()["queued_clean_frames"] == 0


def test_local_audio_pipeline_can_disable_hush_while_retaining_aec(monkeypatch):
    import sys
    import types
    import numpy as np

    created = {}

    class FakeOutputStream:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

        def start(self):
            self.kwargs["callback"](
                np.zeros((16, self.kwargs["channels"]), dtype=np.float32),
                16, None, None,
            )

        def stop(self):
            pass

        def close(self):
            pass

    class FakeResampler:
        def __init__(self, *_args, **_kwargs):
            pass

        def resample_chunk(self, samples, last=False):
            return samples[::3].astype(np.float32)

    class FakeAecCapture:
        def __init__(self, _config, *, on_frame, **_kwargs):
            self.callback = on_frame
            self.running = False

        def start(self):
            self.running = True
            self.callback(types.SimpleNamespace(microphone_clean=[0.1] * 960))

        def status(self):
            return types.SimpleNamespace(
                running=self.running, error=None,
                reference_error=None, microphone_error=None,
            )

        def stop(self):
            self.running = False

    class FakeHush:
        def __init__(self):
            created["hush_created"] = True

    monkeypatch.setattr(
        voice_engine, "ensure_local_audio_dependencies",
        lambda: {"status": "ready", "installed": 0},
    )
    monkeypatch.setitem(sys.modules, "sounddevice", types.SimpleNamespace(
        OutputStream=FakeOutputStream,
        query_devices=lambda **_kwargs: {"max_output_channels": 2},
    ))
    monkeypatch.setitem(sys.modules, "soxr", types.SimpleNamespace(ResampleStream=FakeResampler))
    monkeypatch.setitem(sys.modules, "echoff", types.SimpleNamespace(
        AecCapture=FakeAecCapture,
        AecConfig=lambda **kwargs: types.SimpleNamespace(**kwargs),
    ))
    monkeypatch.setitem(sys.modules, "denoise_rs", types.SimpleNamespace(Hush=FakeHush))

    pipeline = voice_engine.LocalVoiceAudioPipeline(
        aec_enabled=True, noise_suppression_enabled=False
    )
    pipeline.start()
    assert pipeline._capture is not None
    assert pipeline._denoiser is None
    assert "hush_created" not in created
    assert pipeline.status()["aec_enabled"] is True
    assert pipeline.status()["noise_suppression_enabled"] is False
    assert pipeline.read_pcm(timeout=0.1) is not None
    pipeline.close()


def test_local_audio_pipeline_supports_hush_without_echo_cancellation(monkeypatch):
    import sys
    import types
    import numpy as np

    class FakeInputStream:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

        def start(self):
            self.kwargs["callback"](
                np.ones((960, 1), dtype=np.float32) * 0.1, 960, None, None
            )

        def stop(self):
            pass

        def close(self):
            pass

    class FakeResampler:
        def __init__(self, *_args, **_kwargs):
            pass

        def resample_chunk(self, samples, last=False):
            return samples[::3].astype(np.float32)

    class FakeHush:
        def __init__(self):
            self.closed = False

        def push(self, samples):
            return samples

        def close(self):
            self.closed = True

    monkeypatch.setattr(
        voice_engine, "ensure_local_audio_dependencies",
        lambda: {"status": "ready", "installed": 0},
    )
    monkeypatch.setitem(sys.modules, "sounddevice", types.SimpleNamespace(InputStream=FakeInputStream))
    monkeypatch.setitem(sys.modules, "soxr", types.SimpleNamespace(ResampleStream=FakeResampler))
    monkeypatch.setitem(sys.modules, "denoise_rs", types.SimpleNamespace(Hush=FakeHush))

    pipeline = voice_engine.LocalVoiceAudioPipeline(
        aec_enabled=False, noise_suppression_enabled=True
    )
    pipeline.start()
    assert pipeline._capture is None
    assert pipeline._denoiser is not None
    assert pipeline.status()["input_mode"] == "direct_microphone"
    assert pipeline.read_pcm(timeout=0.1) is not None
    pipeline.close()

def test_continuous_vosk_result_removes_only_overlapping_duplicate_words():
    from app import ContinuousVoiceListener

    result = {
        "text": "the the thing",
        "result": [
            {"word": "the", "start": 0.10, "end": 0.32, "conf": 0.91},
            {"word": "the", "start": 0.12, "end": 0.31, "conf": 0.42},
            {"word": "thing", "start": 0.34, "end": 0.72, "conf": 0.95},
        ],
    }
    assert ContinuousVoiceListener._clean_vosk_result(result) == "the thing"


def test_continuous_vosk_result_preserves_genuine_repeated_words():
    from app import ContinuousVoiceListener

    result = {
        "text": "the the thing",
        "result": [
            {"word": "the", "start": 0.10, "end": 0.28, "conf": 0.91},
            {"word": "the", "start": 0.35, "end": 0.55, "conf": 0.88},
            {"word": "thing", "start": 0.60, "end": 0.95, "conf": 0.95},
        ],
    }
    assert ContinuousVoiceListener._clean_vosk_result(result) == "the the thing"


def test_continuous_vosk_result_without_word_timings_is_unchanged():
    from app import ContinuousVoiceListener

    assert ContinuousVoiceListener._clean_vosk_result(
        {"text": "the the thing"}
    ) == "the the thing"

