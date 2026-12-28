"""Offline speech input and Windows text-to-speech for LAZY 5.4."""
from __future__ import annotations
import json, os, queue, threading, time
from pathlib import Path

MODEL_PATH = Path(os.getenv("VOSK_MODEL_PATH", "models/vosk-model-small-en-us-0.15"))
SAMPLE_RATE = 16000

class VoiceEngine:
    def __init__(self):
        self._state = "ready"
        self._message = "Offline voice ready. Press Start listening to speak."
        self._transcript = ""
        self._stop = threading.Event()
        self._thread = None
        self._lock = threading.Lock()
        self._speaking_lock = threading.Lock()

    def status(self):
        with self._lock:
            return {"state": self._state, "message": self._message, "transcript": self._transcript}

    def _set(self, state, message, transcript=""):
        with self._lock:
            self._state, self._message, self._transcript = state, message, transcript

    def start_listening(self):
        if self._thread and self._thread.is_alive():
            return {"status": "already_listening"}
        if not MODEL_PATH.exists():
            raise RuntimeError(f"Vosk speech model is missing: {MODEL_PATH}. Run install_windows.bat again.")
        self._stop.clear()
        self._set("listening", "Listening through your microphone…", "")
        self._thread = threading.Thread(target=self._listen_worker, daemon=True)
        self._thread.start()
        return {"status": "listening"}

    def stop_listening(self):
        self._stop.set()
        self._set("ready", "Listening stopped.")
        return {"status": "stopped"}

    def _listen_worker(self):
        try:
            import sounddevice as sd
            from vosk import KaldiRecognizer, Model
            recognizer = KaldiRecognizer(Model(str(MODEL_PATH)), SAMPLE_RATE)
            audio_queue = queue.Queue()
            def callback(indata, frames, timing, status):
                if status:
                    self._set("listening", f"Microphone notice: {status}")
                audio_queue.put(bytes(indata))
            deadline = time.monotonic() + 20
            with sd.RawInputStream(samplerate=SAMPLE_RATE, blocksize=8000, dtype="int16", channels=1, callback=callback):
                while not self._stop.is_set() and time.monotonic() < deadline:
                    try:
                        data = audio_queue.get(timeout=0.25)
                    except queue.Empty:
                        continue
                    if recognizer.AcceptWaveform(data):
                        text = json.loads(recognizer.Result()).get("text", "").strip()
                        if text:
                            self._set("recognized", "Speech recognised.", text)
                            return
                if not self._stop.is_set():
                    text = json.loads(recognizer.FinalResult()).get("text", "").strip()
                    if text:
                        self._set("recognized", "Speech recognised.", text)
                    else:
                        self._set("ready", "No speech detected. Press Start listening and try again.")
        except Exception as exc:
            self._set("error", f"Microphone or speech recognition error: {exc}")

    def speak(self, text):
        try:
            import pyttsx3
            with self._speaking_lock:
                engine = pyttsx3.init()
                engine.setProperty("rate", 178)
                engine.setProperty("volume", 1.0)
                engine.say(text)
                engine.runAndWait()
                engine.stop()
        except Exception as exc:
            raise RuntimeError(f"Windows text-to-speech failed: {exc}") from exc
