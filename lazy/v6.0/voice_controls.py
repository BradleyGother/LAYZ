"""Local always-on Vosk listener and website voice-control injection."""
from __future__ import annotations
import collections
import json
import queue
import threading
import time
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from voice_engine import SAMPLE_RATE, resolve_model_path
from desktop_agent import execute_action


class ContinuousVoiceListener:
    def __init__(self):
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.pause_event = threading.Event()
        self.worker = None
        self.events_buffer = collections.deque(maxlen=80)
        self.sequence = 0
        self.state = "off"
        self.message = "Always-on microphone is off."
        self.model = None

    def status(self):
        with self.lock:
            return {"state": self.state, "message": self.message, "sequence": self.sequence}

    def start(self):
        with self.lock:
            if self.worker and self.worker.is_alive():
                return {"state": self.state, "message": "Always-on microphone is already enabled."}
            model_path = resolve_model_path()
            if model_path is None:
                raise RuntimeError("No valid local Vosk model was found.")
            self.stop_event.clear()
            self.state = "starting"
            self.message = "Starting local microphone."
            self.worker = threading.Thread(target=self._run, args=(model_path,), daemon=True)
            self.worker.start()
            return {"state": "starting", "message": "Starting local microphone."}

    def pause(self):
        self.pause_event.set()

    def resume(self):
        self.pause_event.clear()

    def stop(self):
        self.stop_event.set()
        worker = self.worker
        if worker and worker.is_alive() and worker is not threading.current_thread():
            worker.join(timeout=3)
        with self.lock:
            if not worker or not worker.is_alive():
                self.state = "off"
                self.message = "Always-on microphone is off."
            return {"state": self.state, "message": self.message}

    def events(self, after=0):
        with self.lock:
            return {"events": [e for e in self.events_buffer if e["sequence"] > after],
                    "sequence": self.sequence, "state": self.state, "message": self.message}

    def _publish(self, phrase):
        phrase = phrase.strip()
        if not phrase:
            return
        with self.lock:
            self.sequence += 1
            self.events_buffer.append({"sequence": self.sequence, "text": phrase})

    def _run(self, model_path):
        audio_queue = queue.Queue(maxsize=24)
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
        try:
            import sounddevice as sd
            from vosk import KaldiRecognizer, Model
            if self.model is None:
                self.model = Model(str(model_path))
            recognizer = KaldiRecognizer(self.model, SAMPLE_RATE)
            with self.lock:
                self.state = "listening"
                self.message = "Listening locally. Microphone audio is not saved."
            last_final = time.monotonic()
            with sd.RawInputStream(samplerate=SAMPLE_RATE, blocksize=4000, dtype="int16",
                                   channels=1, callback=callback):
                while not self.stop_event.is_set():
                    if self.pause_event.is_set():
                        while True:
                            try:
                                audio_queue.get_nowait()
                            except queue.Empty:
                                break
                        recognizer = KaldiRecognizer(self.model, SAMPLE_RATE)
                        time.sleep(0.1)
                        continue
                    try:
                        chunk = audio_queue.get(timeout=0.2)
                    except queue.Empty:
                        continue
                    accepted = recognizer.AcceptWaveform(chunk)
                    del chunk
                    if accepted:
                        self._publish(json.loads(recognizer.Result()).get("text", ""))
                        last_final = time.monotonic()
                    elif time.monotonic() - last_final > 1.15:
                        self._publish(json.loads(recognizer.FinalResult()).get("text", ""))
                        recognizer = KaldiRecognizer(self.model, SAMPLE_RATE)
                        last_final = time.monotonic()
            with self.lock:
                self.state = "off"
                self.message = "Always-on microphone is off."
        except Exception as exc:
            with self.lock:
                self.state = "error"
                self.message = f"Local microphone error: {exc}"

    def shutdown(self):
        self.stop()


def install_voice_controls(app, voice):
    listener = ContinuousVoiceListener()
    router = APIRouter()

    @router.post("/api/voice/always-on")
    async def always_on(request: Request, payload: dict):
        host = request.client.host if request.client else ""
        if host not in {"127.0.0.1", "::1", "localhost", "testclient"}:
            raise HTTPException(403, "LAZY voice control is local-PC only.")
        enabled = payload.get("enabled")
        if not isinstance(enabled, bool):
            raise HTTPException(422, "enabled must be true or false.")
        try:
            return listener.start() if enabled else listener.stop()
        except RuntimeError as exc:
            raise HTTPException(503, str(exc)) from exc

    @router.get("/api/voice/always-on/events")
    async def always_on_events(request: Request, after: int = 0):
        host = request.client.host if request.client else ""
        if host not in {"127.0.0.1", "::1", "localhost", "testclient"}:
            raise HTTPException(403, "LAZY voice control is local-PC only.")
        return listener.events(after)

    @router.post("/api/voice/paste")
    async def paste_to_active_window(request: Request):
        host = request.client.host if request.client else ""
        if host not in {"127.0.0.1", "::1", "localhost", "testclient"}:
            raise HTTPException(403, "LAZY desktop control is local-PC only.")
        try:
            return execute_action({"type": "hotkey", "text": "ctrl+v"})
        except Exception as exc:
            raise HTTPException(503, str(exc)) from exc

    app.include_router(router)

    original_speak = voice.speak
    def speak_without_microphone_loopback(text):
        listener.pause()
        try:
            return original_speak(text)
        finally:
            listener.resume()
    voice.speak = speak_without_microphone_loopback

    @app.middleware("http")
    async def inject_voice_controls(request: Request, call_next):
        response = await call_next(request)
        if request.url.path != "/" or response.status_code != 200:
            return response
        body = b"".join([chunk async for chunk in response.body_iterator])
        marker = b"</body>"
        if marker not in body:
            return Response(body, status_code=response.status_code, headers=dict(response.headers),
                            media_type=response.media_type)
        ui = r"""
<div id="alwaysVoicePanel" style="margin-top:12px;padding:12px;border:1px solid #536b82;background:#111a26">
<label style="display:flex;align-items:center;gap:10px"><input id="alwaysVoiceToggle" type="checkbox" style="width:auto"> Always-on microphone (local/offline)</label>
<div id="alwaysVoiceStatus" class="muted" style="margin-top:6px">Microphone off. Audio is never saved.</div>
<div class="muted" style="margin-top:6px">Voice commands: start recording, stop recording, cancel recording, run task, stop task, refresh screen preview, expand task diagnostics, copy task diagnostics, paste, check for updates, install update and restart, turn voice replies on or off.</div>
</div>
<script>
(()=>{
 const toggle=document.getElementById('alwaysVoiceToggle'), status=document.getElementById('alwaysVoiceStatus');
 if(!toggle||!status)return;
 let sequence=0, timer=null, lastCommand='';
 async function post(url,data={}){const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});const d=await r.json();if(!r.ok)throw Error(d.detail||'Request failed');return d}
 async function enable(on){try{const d=await post('/api/voice/always-on',{enabled:on});status.textContent=d.message||'Microphone state changed.';if(on)poll();else if(timer)clearTimeout(timer)}catch(e){toggle.checked=false;status.textContent=e.message}}
 toggle.addEventListener('change',()=>enable(toggle.checked));
 async function command(raw){
  const t=raw.toLowerCase().replace(/[^a-z0-9 ]/g,' ').replace(/\s+/g,' ').trim();
  if(!t||t===lastCommand)return;lastCommand=t;status.textContent='Heard: '+raw;
  if(/^(start|begin) (the )?(microphone|recording|dictation)$/.test(t)){await post('/api/voice/start');status.textContent='Recording started.';return}
  if(/^(stop|finish|end) (the )?(recording|dictation)$/.test(t)){if(typeof finishDictation==='function')await finishDictation();return}
  if(/^(cancel|discard) (the )?(recording|dictation)$/.test(t)){if(typeof cancelDictation==='function')await cancelDictation();return}
  if(/^(run|start|execute) (the )?(desktop )?task$/.test(t)){if(typeof start==='function')await start();return}
  if(/^(stop|cancel) (the )?(desktop )?task$/.test(t)){if(typeof stop==='function')await stop();return}
  if(/^(refresh|update) (the )?(screen|desktop) preview$/.test(t)){if(typeof refresh==='function')await refresh();return}
  if(/^(expand|open|show) (the )?(task )?diagnostics$/.test(t)){const d=document.querySelector('details');if(d)d.open=true;return}
  if(/^(collapse|close|hide) (the )?(task )?diagnostics$/.test(t)){const d=document.querySelector('details');if(d)d.open=false;return}
  if(/^(copy|copy the) (task )?diagnostics( contents)?$/.test(t)){try{await navigator.clipboard.writeText(document.getElementById('log')?.textContent||'');status.textContent='Diagnostics copied. Paste with Ctrl+V wherever you want.'}catch(e){status.textContent='Clipboard access blocked; open diagnostics and copy manually.'}return}
  if(/^(check|check for) updates$/.test(t)){if(typeof checkUpdates==='function')await checkUpdates();return}
  if(/^(install|apply) (the )?(available )?update( and restart)?$/.test(t)){const b=document.getElementById('installUpdate');if(b&&!b.disabled&&confirm('Install the verified update and restart LAZY now?'))await installUpdate();else status.textContent='No available update, or installation cancelled.';return}
  if(/^(turn|switch) (the )?always on microphone on$/.test(t)){toggle.checked=true;await enable(true);return}
  if(/^(turn|switch) (the )?always on microphone off$/.test(t)||t==='stop listening'){toggle.checked=false;await enable(false);return}
  if(/^(send|submit) (that|message)$/.test(t)){if(typeof sendChat==='function')await sendChat();return}
  if(/^(paste|paste clipboard|paste it)$/.test(t)){await post('/api/voice/paste');status.textContent='Pasted clipboard contents into the active window.';return}
  if(/^(turn|switch) (voice replies|spoken replies) on$/.test(t)){if(!voiceReplies&&typeof toggleSpeech==='function')toggleSpeech();return}
  if(/^(turn|switch) (voice replies|spoken replies) off$/.test(t)){if(voiceReplies&&typeof toggleSpeech==='function')toggleSpeech();return}
  if(/^(clear|reset) (the )?(conversation|chat)$/.test(t)){if(confirm('Clear this conversation?')){document.getElementById('chatlog').innerHTML='';chatHistory=[];pendingDesktopTask=null}return}
  // Unmatched speech is conversation only; it never directly executes a desktop task.
  if(typeof sendChat==='function')await sendChat(raw);
 }
 async function poll(){if(!toggle.checked)return;try{const r=await fetch('/api/voice/always-on/events?after='+sequence);const d=await r.json();if(!r.ok)throw Error(d.detail||'Voice polling failed');for(const e of d.events||[]){sequence=e.sequence;await command(e.text)}if(d.state==='error'){toggle.checked=false;status.textContent=d.message;return}else status.textContent=d.message||'Listening locally.'}catch(e){status.textContent=e.message}timer=setTimeout(poll,350)}
 window.addEventListener('beforeunload',()=>{if(toggle.checked)navigator.sendBeacon('/api/voice/always-on',new Blob([JSON.stringify({enabled:false})],{type:'application/json'}))});
})();
</script>
"""
        body = body.replace(marker, ui.encode("utf-8") + marker)
        headers = dict(response.headers)
        headers.pop("content-length", None)
        headers.pop("content-encoding", None)
        return Response(body, status_code=response.status_code, headers=headers, media_type=response.media_type)

    app.add_event_handler("shutdown", listener.shutdown)
