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

    def stop_speaking(self):
        if self._speech_engine:
            try:
                self._speech_engine.stop()
            except Exception:
                pass

    def _worker(self, model_path):
        try:
            import sounddevice as sd
            from vosk import KaldiRecognizer

            recognizer = KaldiRecognizer(self._get_model(model_path), SAMPLE_RATE)
            audio_queue = queue.Queue()
            parts = []

            def callback(indata, frames, timing, status):
                # Keep the callback short; audio remains in memory on this PC.
                audio_queue.put(bytes(indata))

            deadline = time.monotonic() + 25
            with sd.RawInputStream(
                samplerate=SAMPLE_RATE,
                blocksize=8000,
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
        try:
            import pyttsx3
            engine = pyttsx3.init()
            self._speech_engine = engine
            engine.setProperty("rate", 178)
            engine.say(text)
            engine.runAndWait()
            engine.stop()
            self._speech_engine = None
        except Exception as exc:
            self._speech_engine = None
            raise RuntimeError(f"Speech output failed: {exc}") from exc
