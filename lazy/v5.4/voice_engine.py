"""Offline speech input and Windows text-to-speech for LAZY 5.4."""
from __future__ import annotations

import json
import os
import queue
import threading
import time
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
        self._discard_result = False
        self._speech_engine = None
        self._shutdown_event = threading.Event()

    def status(self):
        with self._lock:
            return {"state": self._state, "message": self._message, "transcript": self._transcript}

    def _set(self, state, message, transcript=""):
        with self._lock:
            self._state, self._message, self._transcript = state, message, transcript

    def start_listening(self):
        if self._shutdown_event.is_set():
            raise RuntimeError("LAZY is shutting down.")
        if self._thread and self._thread.is_alive():
            return {"status": "already_listening"}
        if not MODEL_PATH.exists():
            raise RuntimeError(f"Vosk speech model is missing: {MODEL_PATH}. Run install_windows.bat again.")
        self._stop.clear()
        self._discard_result = False
        self._set("listening", "Listening through your microphone…", "")
        self._thread = threading.Thread(target=self._listen_worker, daemon=True)
        self._thread.start()
        return {"status": "listening"}

    def stop_listening(self):
        # Signal the capture loop, then wait briefly for it to flush pending audio
        # and ask Vosk for its final partial-utterance result.
        self._stop.set()
        worker = self._thread
        if worker and worker.is_alive() and worker is not threading.current_thread():
            worker.join(timeout=4.0)
        if worker and worker.is_alive():
            self._set("stopping", "Finishing your last words…")
        elif self.status()["state"] == "listening":
            self._set("ready", "Listening stopped. No speech was recognised.")
        return {"status": "stopped", **self.status()}

    def cancel_listening(self):
        """Stop capture and discard any partial transcript."""
        self._discard_result = True
        self._stop.set()
        worker = self._thread
        if worker and worker.is_alive() and worker is not threading.current_thread():
            worker.join(timeout=4.0)
        self._set("ready", "Dictation cancelled.")
        return {"status": "cancelled", **self.status()}

    def stop_speaking(self):
        """Ask an active Windows speech engine to stop speaking immediately."""
        engine = self._speech_engine
        if engine is not None:
            try:
                engine.stop()
            except Exception:
                pass

    def shutdown(self):
        """Stop microphone capture and any active text-to-speech playback."""
        self._shutdown_event.set()
        self.cancel_listening()
        self.stop_speaking()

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

            segments = []
            deadline = time.monotonic() + 20
            with sd.RawInputStream(
                samplerate=SAMPLE_RATE,
                blocksize=8000,
                dtype="int16",
                channels=1,
                callback=callback,
            ):
                while not self._stop.is_set() and time.monotonic() < deadline:
                    try:
                        data = audio_queue.get(timeout=0.25)
                    except queue.Empty:
                        continue
                    if recognizer.AcceptWaveform(data):
                        phrase = json.loads(recognizer.Result()).get("text", "").strip()
                        if phrase:
                            segments.append(phrase)

                # The stop button can be pressed while the callback still has
                # audio queued. Feed that audio to Vosk before finalising.
                while True:
                    try:
                        data = audio_queue.get_nowait()
                    except queue.Empty:
                        break
                    if recognizer.AcceptWaveform(data):
                        phrase = json.loads(recognizer.Result()).get("text", "").strip()
                        if phrase:
                            segments.append(phrase)

                final_phrase = json.loads(recognizer.FinalResult()).get("text", "").strip()
                if final_phrase:
                    segments.append(final_phrase)

            transcript = " ".join(segments).strip()
            if self._discard_result:
                self._set("ready", "Dictation cancelled.")
            elif transcript:
                self._set("recognized", "Speech recognised — review or edit before sending.", transcript)
            else:
                self._set("ready", "No speech detected. Press the microphone and try again.")
        except Exception as exc:
            self._set("error", f"Microphone or speech recognition error: {exc}")

    def speak(self, text):
        try:
            import pyttsx3
            if self._shutdown_event.is_set():
                raise RuntimeError("LAZY is shutting down.")
            with self._speaking_lock:
                if self._shutdown_event.is_set():
                    raise RuntimeError("LAZY is shutting down.")
                engine = pyttsx3.init()
                self._speech_engine = engine
                engine.setProperty("rate", 178)
                engine.setProperty("volume", 1.0)
                engine.say(text)
                engine.runAndWait()
                engine.stop()
                self._speech_engine = None
        except Exception as exc:
            self._speech_engine = None
            raise RuntimeError(f"Windows text-to-speech failed: {exc}") from exc
