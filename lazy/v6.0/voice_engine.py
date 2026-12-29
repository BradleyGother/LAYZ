"""Offline Vosk speech input and Windows text-to-speech for LAZY 6.0."""
from __future__ import annotations

import json
import os
import queue
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SMALL_MODEL = ROOT / "models" / "vosk-model-small-en-us-0.15"
PREFERRED_MODEL = ROOT / "models" / "vosk-model-en-us-0.22-lgraph"
# Retained for compatibility with code that imports MODEL_PATH.
MODEL_PATH = PREFERRED_MODEL
SAMPLE_RATE = 16000
STOP_PHRASES = {"stop", "stop lazy", "stop task", "cancel", "cancel task"}


def _is_model_directory(path: Path) -> bool:
    return path.is_dir() and (path / "am" / "final.mdl").is_file() and (path / "conf" / "mfcc.conf").is_file()


def resolve_model_path() -> Path | None:
    """Prefer the intermediate US English model, retaining the small fallback."""
    configured = os.getenv("VOSK_MODEL_PATH")
    if configured:
        path = Path(configured).expanduser()
        return path if _is_model_directory(path) else None
    for candidate in (PREFERRED_MODEL, SMALL_MODEL):
        if _is_model_directory(candidate):
            return candidate
    return None


class VoiceEngine:
    def __init__(self, on_stop=None):
        self._on_stop = on_stop
        self._state = "ready"
        self._message = "Offline voice ready."
        self._transcript = ""
        self._stop = threading.Event()
        self._thread = None
        self._lock = threading.Lock()
        self._model_lock = threading.Lock()
        self._model = None
        self._model_path = None
        self._discard = False
        self._shutdown = threading.Event()
        self._speech_engine = None
        self._speech_thread = None
        self._speech_lock = threading.RLock()
        self._speech_interrupt_event = threading.Event()
        self._speech_preserve_remainder = True
        self._speech_active = False
        self._speech_text = ""
        self._speech_word_start = 0
        self._interrupted_remainder = None

    def status(self):
        with self._lock:
            return {"state": self._state, "message": self._message, "transcript": self._transcript}

    def _set(self, state, message, transcript=""):
        with self._lock:
            self._state, self._message, self._transcript = state, message, transcript

    def _get_model(self, model_path):
        # Vosk model loading is expensive; keep one local model resident for this process.
        with self._model_lock:
            if self._model is None or self._model_path != model_path:
                from vosk import Model
                self._model = Model(str(model_path))
                self._model_path = model_path
            return self._model

    def _handle_phrase(self, parts, phrase):
        phrase = phrase.strip()
        if not phrase:
            return
        parts.append(phrase)
        if phrase.lower() in STOP_PHRASES:
            self._stop.set()
            if self._on_stop:
                self._on_stop()

    def start(self):
        if self._shutdown.is_set():
            raise RuntimeError("LAZY is shutting down.")
        if self._thread and self._thread.is_alive():
            return {"status": "already_listening"}
        model_path = resolve_model_path()
        if model_path is None:
            raise RuntimeError("No valid Vosk model found. Run install_windows.bat again.")
        self._stop.clear()
        self._discard = False
        self._set("listening", f"Listening locally with {model_path.name}…")
        self._thread = threading.Thread(target=self._worker, args=(model_path,), daemon=True)
        self._thread.start()
        return {"status": "listening"}

    def stop(self, cancel=False):
        self._discard = cancel
        self._stop.set()
        worker = self._thread
        # Allow the stream to close and Vosk to flush its final partial phrase.
        if worker and worker.is_alive() and worker is not threading.current_thread():
            worker.join(timeout=12)
        if cancel:
            self._set("ready", "Dictation cancelled.")
        elif worker and worker.is_alive():
            self._set("processing", "Finishing local speech recognition…")
        return self.status()

    def shutdown(self):
        self._shutdown.set()
        self.stop(cancel=True)
        self.stop_speaking()
        worker = self._speech_thread
        if worker and worker.is_alive() and worker is not threading.current_thread():
            worker.join(timeout=2.5)

    def is_speaking(self):
        with self._speech_lock:
            return self._speech_active

    def stop_speaking(self, preserve_remainder=True):
        """Request an interrupt; SAPI5 is stopped by its own COM/event-loop thread."""
        with self._speech_lock:
            if not self._speech_active:
                if not preserve_remainder:
                    self._interrupted_remainder = None
                return False
            self._speech_preserve_remainder = bool(preserve_remainder)
            self._speech_interrupt_event.set()
            return True

    def take_interrupted_remainder(self):
        with self._speech_lock:
            remainder = self._interrupted_remainder
            self._interrupted_remainder = None
            return remainder

    def discard_interrupted_remainder(self):
        with self._speech_lock:
            self._interrupted_remainder = None
            if self._speech_active:
                self._speech_preserve_remainder = False
                self._speech_interrupt_event.set()
            return True

    def _worker(self, model_path):
        try:
            import sounddevice as sd
            from vosk import KaldiRecognizer

            recognizer = KaldiRecognizer(self._get_model(model_path), SAMPLE_RATE)
            # 100 ms frames in a six-entry queue cap push-to-talk audio at 600 ms.
            # Old frames are dropped rather than allowing microphone audio to grow
            # without bound while Vosk or the UI is busy.
            audio_queue = queue.Queue(maxsize=6)
            parts = []

            def callback(indata, frames, timing, status):
                chunk = bytes(indata)
                try:
                    audio_queue.put_nowait(chunk)
                except queue.Full:
                    try:
                        audio_queue.get_nowait()
                    except queue.Empty:
                        pass
                    try:
                        audio_queue.put_nowait(chunk)
                    except queue.Full:
                        pass

            deadline = time.monotonic() + 25
            with sd.RawInputStream(
                samplerate=SAMPLE_RATE,
                blocksize=1600,
                dtype="int16",
                channels=1,
                callback=callback,
            ):
                while not self._stop.is_set() and time.monotonic() < deadline:
                    try:
                        data = audio_queue.get(timeout=0.2)
                    except queue.Empty:
                        continue
                    if recognizer.AcceptWaveform(data):
                        phrase = json.loads(recognizer.Result()).get("text", "").strip()
                        if phrase:
                            self._handle_phrase(parts, phrase)

            # The stream is closed before draining, so no new callback frames can arrive.
            while True:
                try:
                    data = audio_queue.get_nowait()
                except queue.Empty:
                    break
                if recognizer.AcceptWaveform(data):
                    phrase = json.loads(recognizer.Result()).get("text", "").strip()
                    if phrase:
                        self._handle_phrase(parts, phrase)

            final = json.loads(recognizer.FinalResult()).get("text", "").strip()
            if final:
                self._handle_phrase(parts, final)

            transcript = " ".join(parts).strip()
            if self._discard:
                self._set("ready", "Dictation cancelled.")
            elif transcript:
                self._set("recognized", "Speech recognised locally.", transcript)
            else:
                self._set("ready", "No speech detected.")
        except Exception as exc:
            self._set("error", f"Microphone or Vosk error: {exc}")

    def speak(self, text):
        if self._shutdown.is_set():
            raise RuntimeError("LAZY is shutting down.")
        if not isinstance(text, str) or not text.strip():
            return
        engine = None
        loop_started = False
        try:
            import pyttsx3
            engine = pyttsx3.init()
            with self._speech_lock:
                self._interrupted_remainder = None
                self._speech_interrupt_event.clear()
                self._speech_preserve_remainder = True
                self._speech_text = text
                self._speech_word_start = 0
                self._speech_engine = engine
                self._speech_thread = threading.current_thread()
                self._speech_active = True
            engine.setProperty("rate", 178)

            def remember_word(name=None, location=0, length=0):
                # Retain a text cursor only; no TTS or microphone audio is stored.
                with self._speech_lock:
                    self._speech_word_start = max(0, min(int(location), len(text)))

            try:
                engine.connect("started-word", remember_word)
            except Exception:
                # Some SAPI5/pyttsx3 drivers may omit word events.
                pass

            # Use pyttsx3's externally-pumped event loop. On Windows, SAPI5
            # COM objects and their message pump stay on this same thread.
            engine.startLoop(useDriverLoop=False)
            loop_started = True
            engine.say(text)
            while engine.isBusy() and not self._speech_interrupt_event.is_set():
                engine.iterate()
                time.sleep(0.01)

            if self._speech_interrupt_event.is_set():
                with self._speech_lock:
                    start = max(0, min(self._speech_word_start, len(text)))
                    preserve = self._speech_preserve_remainder
                    self._interrupted_remainder = text[start:].lstrip() if preserve else None

                # This call is intentionally on the same thread that created
                # and pumps SAPI5. Never call the COM-backed engine from Vosk's thread.
                engine.stop()
                stop_deadline = time.monotonic() + 2.0
                while engine.isBusy() and time.monotonic() < stop_deadline:
                    engine.iterate()
                    time.sleep(0.01)
        except Exception as exc:
            raise RuntimeError(f"Speech output failed: {exc}") from exc
        finally:
            if engine is not None and loop_started:
                try:
                    engine.endLoop()
                except Exception:
                    pass
            with self._speech_lock:
                if engine is not None and self._speech_engine is engine:
                    self._speech_engine = None
                    self._speech_thread = None
                    self._speech_active = False
                    self._speech_text = ""
                    self._speech_word_start = 0
                    self._speech_interrupt_event.clear()
                elif engine is None:
                    self._speech_active = False
                    self._speech_text = ""
                    self._speech_word_start = 0
                    self._speech_interrupt_event.clear()

LOCAL_AUDIO_PACKAGES = (
    "echoff==0.3.0",
    "livekit==1.1.18",
    "PyAudioWPatch==0.2.12.8",
    "voice-denoisers==0.3.0",
    "soxr==1.2.0",
)


def _planned_package_replacements(plan, installed):
    """Return planned changes to already-installed package versions."""
    replacements = []
    for item in plan.get("install", []):
        metadata = item.get("metadata", {})
        name = str(metadata.get("name", "")).casefold().replace("_", "-").replace(".", "-")
        version = str(metadata.get("version", ""))
        current = installed.get(name)
        if current is not None and current != version:
            replacements.append(name + " " + current + " -> " + version)
    return replacements


def ensure_local_audio_dependencies():
    """Install missing pinned audio packages without changing existing packages.

    Downloads are package-only and are not audio uploads. Pip's persistent cache
    is disabled. Any plan that would replace an installed distribution is refused.
    """
    import importlib.metadata
    import subprocess
    import sys
    import tempfile

    if os.name != "nt":
        raise RuntimeError("The local AEC voice pipeline currently supports Windows only.")

    def normalized(name):
        return name.casefold().replace("_", "-").replace(".", "-")

    installed = {}
    for distribution in importlib.metadata.distributions():
        name = distribution.metadata.get("Name")
        if name:
            installed[normalized(name)] = distribution.version

    required = {
        normalized(package.split("==", 1)[0]): package.split("==", 1)[1]
        for package in LOCAL_AUDIO_PACKAGES
    }
    mismatched = [
        name + " " + installed[name] + " (required " + version + ")"
        for name, version in required.items()
        if name in installed and installed[name] != version
    ]
    if mismatched:
        raise RuntimeError(
            "LAZY will not replace existing audio packages: " + ", ".join(mismatched)
        )

    missing = [
        package for package in LOCAL_AUDIO_PACKAGES
        if normalized(package.split("==", 1)[0]) not in installed
    ]
    if not missing:
        return {"status": "ready", "installed": 0}

    with tempfile.TemporaryDirectory(prefix="lazy-audio-deps-") as temporary:
        report_path = Path(temporary) / "pip-report.json"
        base = [
            sys.executable, "-m", "pip", "install",
            "--no-cache-dir", "--only-binary=:all:",
            "--disable-pip-version-check",
        ]
        dry_run = subprocess.run(
            [*base, "--dry-run", "--report", str(report_path), *missing],
            capture_output=True, text=True, timeout=180,
        )
        if dry_run.returncode != 0:
            raise RuntimeError(
                "Local audio dependency compatibility check failed; no packages were installed: "
                + dry_run.stderr[-1200:]
            )
        try:
            plan = json.loads(report_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimeError("Pip did not produce a valid dependency plan.") from exc

        replacements = _planned_package_replacements(plan, installed)
        if replacements:
            raise RuntimeError(
                "Local audio setup would change existing packages; nothing was installed: "
                + ", ".join(replacements)
            )

        install = subprocess.run(
            [*base, *missing], capture_output=True, text=True, timeout=300,
        )
        if install.returncode != 0:
            raise RuntimeError(
                "Could not install the missing local audio packages: "
                + install.stderr[-1200:]
            )
        check = subprocess.run(
            [sys.executable, "-m", "pip", "check"],
            capture_output=True, text=True, timeout=60,
        )
        if check.returncode != 0:
            raise RuntimeError(
                "Local audio packages installed, but pip found dependency conflicts: "
                + check.stdout[-800:] + check.stderr[-800:]
            )

    return {"status": "ready", "installed": len(missing)}


class LocalVoiceAudioPipeline:
    """Local microphone pipeline with independently selectable AEC and Hush stages."""

    AEC_RATE = 48_000
    ASR_RATE = 16_000
    OUTPUT_QUEUE_FRAMES = 6  # 120 ms maximum of temporary float32 audio.

    def __init__(self, *, output_queue_frames=OUTPUT_QUEUE_FRAMES,
                 aec_enabled=True, noise_suppression_enabled=True):
        if output_queue_frames < 1 or output_queue_frames > 12:
            raise ValueError("output_queue_frames must be between 1 and 12")
        self._frames = queue.Queue(maxsize=output_queue_frames)
        self.aec_enabled = bool(aec_enabled)
        self.noise_suppression_enabled = bool(noise_suppression_enabled)
        self._capture = None
        self._input_stream = None
        self._keepalive = None
        self._denoiser = None
        self._resampler = None
        self._numpy = None
        self._running = False
        self._closed = False
        self._lock = threading.Lock()
        self.dropped_clean_frames = 0
        self.processed_frames = 0

    @staticmethod
    def _write_silence(outdata, frames, timing, status):
        # Keep the Windows render endpoint clocked for WASAPI loopback; no sound is emitted.
        outdata.fill(0)

    def _queue_frame(self, samples):
        # Copy only the mono microphone samples; never retain an input callback buffer.
        clean = tuple(samples)
        try:
            self._frames.put_nowait(clean)
        except queue.Full:
            try:
                self._frames.get_nowait()
            except queue.Empty:
                pass
            with self._lock:
                self.dropped_clean_frames += 1
            try:
                self._frames.put_nowait(clean)
            except queue.Full:
                with self._lock:
                    self.dropped_clean_frames += 1

    def _on_aec_frame(self, frame):
        # Do not retain AecFrame: it also contains raw microphone and speaker samples.
        self._queue_frame(frame.microphone_clean)

    def _on_microphone_frame(self, indata, frames, timing, status):
        # Direct baseline path when echo cancellation is disabled.
        self._queue_frame(indata[:, 0])

    def start(self):
        if self._closed:
            raise RuntimeError("The local voice audio pipeline has been closed.")
        if self._running:
            return
        try:
            ensure_local_audio_dependencies()
            import numpy as np
            import sounddevice as sd
            import soxr

            self._numpy = np
            self._resampler = soxr.ResampleStream(
                self.AEC_RATE, self.ASR_RATE, 1, dtype="float32"
            )
            if self.noise_suppression_enabled:
                from denoise_rs import Hush
                self._denoiser = Hush()

            if self.aec_enabled:
                from echoff import AecCapture, AecConfig

                # Digital silence keeps WASAPI loopback active without audible output.
                output_info = sd.query_devices(kind="output")
                output_channels = min(2, int(output_info.get("max_output_channels") or 0))
                if output_channels < 1:
                    raise RuntimeError("No default Windows playback endpoint is available for loopback reference.")
                self._keepalive = sd.OutputStream(
                    samplerate=self.AEC_RATE, blocksize=960, channels=output_channels,
                    dtype="float32", callback=self._write_silence,
                )
                self._keepalive.start()
                config = AecConfig(
                    sample_rate=self.AEC_RATE, channels=1, block_duration_s=0.020,
                    stream_delay_ms=50, noise_suppression=False, high_pass_filter=True,
                    automatic_gain_control=False, queue_fatal_s=0.5, startup_timeout_s=5.0,
                )
                self._capture = AecCapture(
                    config, on_frame=self._on_aec_frame, output_dir=None,
                    console_diagnostics=False,
                )
                self._capture.start()
            else:
                # Genuine unfiltered microphone input: no loopback/AEC stage is created.
                self._input_stream = sd.InputStream(
                    samplerate=self.AEC_RATE, blocksize=960, channels=1,
                    dtype="float32", callback=self._on_microphone_frame,
                )
                self._input_stream.start()
            self._running = True
        except Exception as exc:
            self.stop()
            mode = "echo cancellation" if self.aec_enabled else "direct microphone"
            raise RuntimeError(
                "The local " + mode + " audio pipeline could not start: " + str(exc)
            ) from exc

    def read_pcm(self, timeout=0.2):
        """Return one short 16 kHz PCM16 frame, or None on timeout."""
        if not self._running:
            raise RuntimeError("The local voice audio pipeline is not running.")
        if self._capture is not None:
            snapshot = self._capture.status()
            if (not snapshot.running or snapshot.error
                    or snapshot.reference_error or snapshot.microphone_error):
                detail = snapshot.error or snapshot.reference_error or snapshot.microphone_error or "capture stopped"
                self.stop()
                raise RuntimeError("Local AEC capture failed: " + str(detail))
        deadline = time.monotonic() + max(0.0, timeout)
        while self._running:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            try:
                microphone_frame = self._frames.get(timeout=remaining)
            except queue.Empty:
                return None
            try:
                incoming = self._numpy.asarray(microphone_frame, dtype=self._numpy.float32)
                at_16k = self._resampler.resample_chunk(incoming, last=False)
                del microphone_frame, incoming
                if at_16k.size == 0:
                    continue
                if self._denoiser is not None:
                    processed = self._denoiser.push(at_16k)
                    del at_16k
                else:
                    processed = at_16k
                if processed.size == 0:
                    continue
                pcm = (
                    self._numpy.clip(processed, -1.0, 1.0) * 32767.0
                ).astype(self._numpy.int16).tobytes()
                del processed
                with self._lock:
                    self.processed_frames += 1
                return pcm
            except Exception as exc:
                self.stop()
                raise RuntimeError("Local voice audio processing failed: " + str(exc)) from exc
        return None

    def clear_pending_audio(self):
        """Discard queued microphone frames immediately."""
        while True:
            try:
                self._frames.get_nowait()
            except queue.Empty:
                return

    def status(self):
        with self._lock:
            return {
                "running": self._running,
                "aec_enabled": self.aec_enabled,
                "noise_suppression_enabled": self.noise_suppression_enabled,
                "input_mode": "aec" if self.aec_enabled else "direct_microphone",
                "queued_clean_frames": self._frames.qsize(),
                "max_clean_frames": self._frames.maxsize,
                "queued_clean_audio_ms": self._frames.qsize() * 20,
                "max_queued_clean_audio_ms": self._frames.maxsize * 20,
                "aec_capture_queue_limit_ms": 500 if self.aec_enabled else 0,
                "dropped_clean_frames": self.dropped_clean_frames,
                "processed_frames": self.processed_frames,
                "records_to_disk": False,
            }

    def stop(self):
        self._running = False
        capture, self._capture = self._capture, None
        if capture is not None:
            try:
                capture.stop()
            except Exception:
                pass
        input_stream, self._input_stream = self._input_stream, None
        if input_stream is not None:
            try:
                input_stream.stop()
            except Exception:
                pass
            try:
                input_stream.close()
            except Exception:
                pass
        keepalive, self._keepalive = self._keepalive, None
        if keepalive is not None:
            try:
                keepalive.stop()
            except Exception:
                pass
            try:
                keepalive.close()
            except Exception:
                pass
        denoiser, self._denoiser = self._denoiser, None
        if denoiser is not None:
            try:
                denoiser.close()
            except Exception:
                pass
        self._resampler = None
        self._numpy = None
        self.clear_pending_audio()

    def close(self):
        self.stop()
        self._closed = True
