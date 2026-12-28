"""Offline Vosk speech input and Windows text-to-speech for LAZY 6.0."""
from __future__ import annotations
import json, os, queue, threading, time
from pathlib import Path
MODEL_PATH=Path(os.getenv("VOSK_MODEL_PATH","models/vosk-model-small-en-us-0.15"))
SAMPLE_RATE=16000
STOP_PHRASES={"stop","stop lazy","stop task","cancel","cancel task"}

class VoiceEngine:
    def __init__(self,on_stop=None):
        self._on_stop=on_stop
        self._state="ready"; self._message="Offline voice ready."; self._transcript=""
        self._stop=threading.Event(); self._thread=None; self._lock=threading.Lock()
        self._discard=False; self._shutdown=threading.Event(); self._speech_engine=None
    def status(self):
        with self._lock:return {"state":self._state,"message":self._message,"transcript":self._transcript}
    def _set(self,state,message,transcript=""):
        with self._lock:self._state,self._message,self._transcript=state,message,transcript
    def _handle_phrase(self,parts,phrase):
        phrase=phrase.strip()
        if not phrase:return
        parts.append(phrase)
        if phrase.lower() in STOP_PHRASES:
            self._stop.set()
            if self._on_stop:self._on_stop()
    def start(self):
        if self._shutdown.is_set():raise RuntimeError("LAZY is shutting down.")
        if self._thread and self._thread.is_alive():return {"status":"already_listening"}
        if not MODEL_PATH.exists():raise RuntimeError("Vosk model missing. Run install_windows.bat again.")
        self._stop.clear();self._discard=False;self._set("listening","Listening locally…")
        self._thread=threading.Thread(target=self._worker,daemon=True);self._thread.start()
        return {"status":"listening"}
    def stop(self,cancel=False):
        self._discard=cancel;self._stop.set();worker=self._thread
        if worker and worker.is_alive() and worker is not threading.current_thread():worker.join(timeout=4)
        if cancel:self._set("ready","Dictation cancelled.")
        return self.status()
    def shutdown(self):
        self._shutdown.set();self.stop(cancel=True);self.stop_speaking()
    def stop_speaking(self):
        if self._speech_engine:
            try:self._speech_engine.stop()
            except Exception:pass
    def _worker(self):
        try:
            import sounddevice as sd
            from vosk import KaldiRecognizer,Model
            recognizer=KaldiRecognizer(Model(str(MODEL_PATH)),SAMPLE_RATE);q=queue.Queue();parts=[]
            def callback(indata,frames,timing,status):q.put(bytes(indata))
            deadline=time.monotonic()+25
            with sd.RawInputStream(samplerate=SAMPLE_RATE,blocksize=8000,dtype="int16",channels=1,callback=callback):
                while not self._stop.is_set() and time.monotonic()<deadline:
                    try:data=q.get(timeout=.2)
                    except queue.Empty:continue
                    if recognizer.AcceptWaveform(data):
                        phrase=json.loads(recognizer.Result()).get("text","").strip()
                        if phrase:self._handle_phrase(parts,phrase)
                while True:
                    try:data=q.get_nowait()
                    except queue.Empty:break
                    recognizer.AcceptWaveform(data)
                final=json.loads(recognizer.FinalResult()).get("text","").strip()
                if final:self._handle_phrase(parts,final)
            transcript=" ".join(parts).strip()
            if self._discard:self._set("ready","Dictation cancelled.")
            elif transcript:self._set("recognized","Speech recognised.",transcript)
            else:self._set("ready","No speech detected.")
        except Exception as exc:self._set("error",f"Microphone or Vosk error: {exc}")
    def speak(self,text):
        if self._shutdown.is_set():raise RuntimeError("LAZY is shutting down.")
        try:
            import pyttsx3
            engine=pyttsx3.init();self._speech_engine=engine;engine.setProperty("rate",178)
            engine.say(text);engine.runAndWait();engine.stop();self._speech_engine=None
        except Exception as exc:
            self._speech_engine=None;raise RuntimeError(f"Speech output failed: {exc}") from exc
