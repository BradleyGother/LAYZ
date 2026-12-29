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
        self._speech_lock = threading.RLock()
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

    def is_speaking(self):
        with self._speech_lock:
            return self._speech_active

    def stop_speaking(self, preserve_remainder=True):
        """Stop TTS promptly; optionally retain only the unspoken text remainder."""
        with self._speech_lock:
            engine = self._speech_engine
            if self._speech_active and preserve_remainder:
                start = max(0, min(self._speech_word_start, len(self._speech_text)))
                self._interrupted_remainder = self._speech_text[start:].lstrip()
            elif not preserve_remainder:
                self._interrupted_remainder = None
        if engine is not None:
            try:
                engine.stop()
                return True
            except Exception:
                return False
        return False

    def take_interrupted_remainder(self):
        with self._speech_lock:
            remainder = self._interrupted_remainder
            self._interrupted_remainder = None
            return remainder

    def discard_interrupted_remainder(self):
        with self._speech_lock:
            self._interrupted_remainder = None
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
        try:
            import pyttsx3
            engine = pyttsx3.init()
            with self._speech_lock:
                self._interrupted_remainder = None
                self._speech_text = text
                self._speech_word_start = 0
                self._speech_engine = engine
                self._speech_active = True
            engine.setProperty("rate", 178)

            def remember_word(_name, location, _length):
                # Retain a text cursor only; no TTS or microphone audio is stored.
                with self._speech_lock:
                    self._speech_word_start = max(0, min(int(location), len(text)))

            try:
                engine.connect("started-word", remember_word)
            except Exception:
                # Some SAPI/pyttsx3 drivers do not emit started-word callbacks.
                pass
            engine.say(text)
            engine.runAndWait()
            try:
                engine.stop()
            except Exception:
                pass
        except Exception as exc:
            raise RuntimeError(f"Speech output failed: {exc}") from exc
        finally:
            with self._speech_lock:
                if engine is not None and self._speech_engine is engine:
                    self._speech_engine = None
                    self._speech_active = False
                    self._speech_text = ""
                    self._speech_word_start = 0
                elif engine is None:
                    self._speech_active = False
                    self._speech_text = ""
                    self._speech_word_start = 0
