"""LAZY 6.0 local API — conversational chat separated from desktop tasks."""
from __future__ import annotations
import os, asyncio, threading, json, secrets
import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from agent_runtime import AgentController
from desktop_agent import capture_screen, screen_size, copy_text_to_clipboard
from voice_engine import VoiceEngine
from update_manager import check_for_updates, stage_update_and_restart
"""Local always-on Vosk listener and website voice-control injection."""
import collections
import json
import queue
import threading
import time
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from voice_engine import SAMPLE_RATE, resolve_model_path, LocalVoiceAudioPipeline
from desktop_agent import execute_action


class ContinuousVoiceListener:
    def __init__(self, voice=None, pipeline_factory=None,
                 aec_enabled=True, noise_suppression_enabled=True):
        self.lock = threading.Lock()
        self.aec_enabled = bool(aec_enabled)
        self.noise_suppression_enabled = bool(noise_suppression_enabled)
        self.stop_event = threading.Event()
        self.pause_event = threading.Event()
        self.worker = None
        self.events_buffer = collections.deque(maxlen=80)
        self.sequence = 0
        self.state = "off"
        self.message = "Always-on microphone is off."
        self.model = None
        self.voice = voice
        self.pipeline_factory = pipeline_factory or LocalVoiceAudioPipeline
        self.pipeline = None

    def status(self):
        with self.lock:
            result = {"state": self.state, "message": self.message, "sequence": self.sequence}
        if self.pipeline is not None:
            result.update(self.pipeline.status())
        return result

    def start(self):
        with self.lock:
            if self.worker and self.worker.is_alive():
                return {"state": self.state, "message": "Always-on microphone is already enabled."}
            model_path = resolve_model_path()
            if model_path is None:
                raise RuntimeError("No valid local Vosk model was found.")
            self.stop_event.clear()
            self.pause_event.clear()
            self.events_buffer.clear()
            # Keep the sequence cursor monotonic across stop/restart cycles so
            # the browser's existing polling cursor never skips later events.
            self.state = "starting"
            modes = []
            if self.aec_enabled:
                modes.append("echo cancellation")
            if self.noise_suppression_enabled:
                modes.append("noise suppression")
            mode_text = " + ".join(modes) if modes else "direct microphone (no filtering)"
            self.message = "Starting local microphone with " + mode_text + "."
            self.worker = threading.Thread(target=self._run, args=(model_path,), daemon=True)
            self.worker.start()
            return {"state": "starting", "message": self.message}

    def audio_settings(self):
        return {
            "aec_enabled": self.aec_enabled,
            "noise_suppression_enabled": self.noise_suppression_enabled,
            "state": self.state,
        }

    def configure_audio(self, aec_enabled, noise_suppression_enabled):
        if not isinstance(aec_enabled, bool) or not isinstance(noise_suppression_enabled, bool):
            raise ValueError("Audio processing settings must be true or false.")
        changed = (
            self.aec_enabled != aec_enabled
            or self.noise_suppression_enabled != noise_suppression_enabled
        )
        if not changed:
            return {**self.audio_settings(), "message": "Audio settings are unchanged."}
        was_running = bool(self.worker and self.worker.is_alive())
        if was_running:
            stopped = self.stop()
            if self.worker and self.worker.is_alive():
                raise RuntimeError("The microphone is still shutting down. Please try again in a moment.")
        self.aec_enabled = aec_enabled
        self.noise_suppression_enabled = noise_suppression_enabled
        if was_running:
            result = self.start()
            return {
                **self.audio_settings(),
                "message": "Audio settings applied. The microphone restarted; any unfinished phrase was discarded to prevent mixing audio modes.",
                "restart": result.get("state") == "starting",
            }
        return {
            **self.audio_settings(),
            "message": "Audio settings saved. They will apply the next time always-on voice chat is enabled.",
            "restart": False,
        }

    def pause(self):
        self.pause_event.set()
        pipeline = self.pipeline
        if pipeline is not None:
            pipeline.clear_pending_audio()

    def resume(self):
        pipeline = self.pipeline
        if pipeline is not None:
            pipeline.clear_pending_audio()
        self.pause_event.clear()

    def stop(self):
        self.stop_event.set()
        worker = self.worker
        if worker and worker.is_alive() and worker is not threading.current_thread():
            worker.join(timeout=8)
        with self.lock:
            if not worker or not worker.is_alive():
                self.state = "off"
                self.message = "Always-on microphone is off. Temporary audio buffers cleared."
                self.events_buffer.clear()
            return {"state": self.state, "message": self.message}

    def events(self, after=0):
        with self.lock:
            delivered = [e for e in self.events_buffer if e["sequence"] > after]
            if delivered:
                last_delivered = delivered[-1]["sequence"]
                while self.events_buffer and self.events_buffer[0]["sequence"] <= last_delivered:
                    self.events_buffer.popleft()
            else:
                while self.events_buffer and self.events_buffer[0]["sequence"] <= after:
                    self.events_buffer.popleft()
            return {"events": delivered, "sequence": self.sequence,
                    "state": self.state, "message": self.message}

    @staticmethod
    def _clean_vosk_result(result):
        """Remove only adjacent duplicate words whose Vosk timings overlap.

        Genuine spoken repetitions have separate time spans and are preserved.
        When word timing metadata is absent, leave Vosk's text untouched.
        """
        text = str(result.get("text", "") or "").strip()
        words = result.get("result")
        if not isinstance(words, list) or not words:
            return text
        cleaned = []
        for item in words:
            if not isinstance(item, dict):
                continue
            word = str(item.get("word", "") or "").strip()
            if not word:
                continue
            try:
                start = float(item["start"])
                end = float(item["end"])
            except (KeyError, TypeError, ValueError):
                cleaned.append((word, None, None))
                continue
            normalized = word.casefold().strip(".,!?;:")
            if cleaned:
                previous, previous_start, previous_end = cleaned[-1]
                previous_normalized = previous.casefold().strip(".,!?;:")
                if (normalized and normalized == previous_normalized
                        and previous_start is not None and previous_end is not None):
                    overlap = min(previous_end, end) - max(previous_start, start)
                    shorter = max(0.001, min(previous_end - previous_start, end - start))
                    if overlap / shorter >= 0.5:
                        continue
            cleaned.append((word, start, end))
        if not cleaned:
            return text
        # Use timed words only when every word was represented with valid timings.
        if any(start is None for _, start, _ in cleaned):
            return text
        return " ".join(word for word, _, _ in cleaned).strip() or text

    @staticmethod
    def _process_audio_chunk(recognizer, chunk):
        """Return Vosk endpoint text or partial text from already-cleaned PCM16 audio."""
        if recognizer.AcceptWaveform(chunk):
            result = json.loads(recognizer.Result())
            return True, ContinuousVoiceListener._clean_vosk_result(result)
        partial = json.loads(recognizer.PartialResult()).get("partial", "").strip()
        return False, partial

    def _publish_activity(self, barge_in=False):
        with self.lock:
            self.sequence += 1
            self.events_buffer.append({
                "sequence": self.sequence,
                "type": "barge_in" if barge_in else "speech_activity",
            })

    @staticmethod
    def _is_credible_barge_in(partial):
        """Reject short AEC/TTS echo fragments before interrupting local speech."""
        words = str(partial or "").lower().split()
        if not words:
            return False
        normalized = " ".join(words)
        interrupt_words = {"stop", "wait", "no", "hey", "lazy", "cancel", "pause"}
        if normalized in interrupt_words:
            return True
        echo_fillers = {"a", "an", "the", "uh", "um", "er", "hmm", "mm", "ah", "oh"}
        if all(word in echo_fillers for word in words):
            return False
        if len(words) >= 2:
            return True
        return len(words[0]) >= 5

    def _handle_partial_speech(self):
        """Interrupt current TTS after a credible user-speech partial is detected."""
        interrupted = bool(self.voice and self.voice.is_speaking())
        if interrupted:
            self.voice.stop_speaking(preserve_remainder=True)
        self._publish_activity(barge_in=interrupted)
        return interrupted

    def _publish(self, phrase):
        phrase = phrase.strip()
        if not phrase:
            return
        # Text-only handoff, capped independently of the audio pipeline.
        phrase = phrase[:4000]
        with self.lock:
            self.sequence += 1
            self.events_buffer.append({"sequence": self.sequence, "type": "phrase", "text": phrase})

    def _run(self, model_path):
        pipeline = None
        try:
            pipeline = self.pipeline_factory(
                aec_enabled=self.aec_enabled,
                noise_suppression_enabled=self.noise_suppression_enabled,
            )
            self.pipeline = pipeline
            from vosk import KaldiRecognizer, Model

            if self.model is None:
                self.model = Model(str(model_path))
            pipeline.start()
            recognizer = KaldiRecognizer(self.model, SAMPLE_RATE)
            recognizer.SetWords(True)
            with self.lock:
                self.state = "listening"
                active_modes = []
                if self.aec_enabled:
                    active_modes.append("echo cancellation")
                if self.noise_suppression_enabled:
                    active_modes.append("noise suppression")
                mode_text = " + ".join(active_modes) if active_modes else "direct microphone"
                self.message = "Listening locally using " + mode_text + ". Audio is never recorded."
            speech_active = False
            last_activity_publish = 0.0
            speech_during_tts = False
            barge_in_triggered = False
            was_tts_active = False
            while not self.stop_event.is_set():
                if self.pause_event.is_set():
                    pipeline.clear_pending_audio()
                    recognizer = KaldiRecognizer(self.model, SAMPLE_RATE)
                    recognizer.SetWords(True)
                    speech_active = False
                    last_activity_publish = 0.0
                    self.stop_event.wait(0.05)
                    continue
                tts_active = bool(self.voice and self.voice.is_speaking())
                if was_tts_active and not tts_active and not barge_in_triggered:
                    # Discard the tiny queued tail of LAZY's own playback and
                    # reset Vosk so an echo fragment cannot become a chat message.
                    pipeline.clear_pending_audio()
                    recognizer = KaldiRecognizer(self.model, SAMPLE_RATE)
                    recognizer.SetWords(True)
                    speech_active = False
                    last_activity_publish = 0.0
                    speech_during_tts = False
                was_tts_active = tts_active

                pcm = pipeline.read_pcm(timeout=0.2)
                if pcm is None:
                    continue
                accepted, text = self._process_audio_chunk(recognizer, pcm)
                del pcm
                if accepted:
                    speech_active = False
                    last_activity_publish = 0.0
                    if text and (not speech_during_tts or barge_in_triggered):
                        self._publish(text)
                    # An endpoint heard during TTS without a credible barge-in
                    # is playback echo, not a new user utterance.
                    speech_during_tts = False
                    barge_in_triggered = False
                    del text
                elif text:
                    now = time.monotonic()
                    if tts_active:
                        speech_during_tts = True
                        if (not barge_in_triggered
                                and self._is_credible_barge_in(text)):
                            self._handle_partial_speech()
                            barge_in_triggered = True
                            speech_active = True
                            last_activity_publish = now
                        elif barge_in_triggered and now - last_activity_publish >= 0.35:
                            self._publish_activity()
                            last_activity_publish = now
                    elif speech_during_tts and not barge_in_triggered:
                        # Do not surface a trailing partial from LAZY's own audio.
                        pass
                    elif not speech_active:
                        self._publish_activity()
                        speech_active = True
                        last_activity_publish = now
                    elif now - last_activity_publish >= 0.35:
                        # Keep the silence timer alive while the user continues
                        # speaking, without flooding the text-only event buffer.
                        self._publish_activity()
                        last_activity_publish = now
                    del text
                else:
                    speech_active = False
                    last_activity_publish = 0.0
            with self.lock:
                self.state = "off"
                self.message = "Always-on microphone is off. Temporary audio buffers cleared."
        except Exception as exc:
            with self.lock:
                self.state = "error"
                self.message = f"Local microphone audio / Vosk error: {exc}"
        finally:
            if pipeline is not None:
                pipeline.close()
            self.pipeline = None
            # Never retain pending speech events or audio after listener shutdown.
            if self.stop_event.is_set():
                with self.lock:
                    self.events_buffer.clear()

    def shutdown(self):
        self.stop()


def install_voice_controls(app, voice):
    listener = ContinuousVoiceListener(voice=voice)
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

    @router.get("/api/voice/settings")
    async def get_voice_settings(request: Request):
        host = request.client.host if request.client else ""
        if host not in {"127.0.0.1", "::1", "localhost", "testclient"}:
            raise HTTPException(403, "LAZY voice control is local-PC only.")
        return listener.audio_settings()

    @router.post("/api/voice/settings")
    async def set_voice_settings(request: Request, payload: dict):
        host = request.client.host if request.client else ""
        if host not in {"127.0.0.1", "::1", "localhost", "testclient"}:
            raise HTTPException(403, "LAZY voice control is local-PC only.")
        aec_enabled = payload.get("aec_enabled")
        noise_enabled = payload.get("noise_suppression_enabled")
        if not isinstance(aec_enabled, bool) or not isinstance(noise_enabled, bool):
            raise HTTPException(422, "aec_enabled and noise_suppression_enabled must be true or false.")
        try:
            return listener.configure_audio(aec_enabled, noise_enabled)
        except (RuntimeError, ValueError) as exc:
            raise HTTPException(503, str(exc)) from exc

    @router.get("/api/voice/always-on/events")
    async def always_on_events(request: Request, after: int = 0):
        host = request.client.host if request.client else ""
        if host not in {"127.0.0.1", "::1", "localhost", "testclient"}:
            raise HTTPException(403, "LAZY voice control is local-PC only.")
        return listener.events(after)

    @router.post("/api/voice/copy")
    async def copy_diagnostics(request: Request, payload: dict):
        host = request.client.host if request.client else ""
        if host not in {"127.0.0.1", "::1", "localhost", "testclient"}:
            raise HTTPException(403, "LAZY desktop control is local-PC only.")
        text = payload.get("text")
        try:
            return copy_text_to_clipboard(text)
        except (ValueError, RuntimeError, OSError) as exc:
            raise HTTPException(503, str(exc)) from exc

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

    original_start = voice.start
    original_stop = voice.stop
    def pause_continuous_for_dictation():
        # Push-to-talk remains available as a separate mode. Stop any current
        # TTS first; always-on mode itself stays live during normal TTS playback.
        voice.stop_speaking(preserve_remainder=True)
        listener.pause()
        try:
            return original_start()
        except Exception:
            listener.resume()
            raise
    def resume_continuous_after_dictation(*args, **kwargs):
        try:
            return original_stop(*args, **kwargs)
        finally:
            listener.resume()
    voice.start = pause_continuous_for_dictation
    voice.stop = resume_continuous_after_dictation

    @app.middleware("http")
    async def inject_voice_controls(request: Request, call_next):
        response = await call_next(request)
        if request.url.path != "/" or response.status_code != 200:
            return response
        body = b"".join([chunk async for chunk in response.body_iterator])
        marker = b'<div class="layout">'
        if marker not in body:
            return Response(body, status_code=response.status_code, headers=dict(response.headers),
                            media_type=response.media_type)
        ui = r"""
<div id="alwaysVoicePanel" style="display:grid;grid-template-columns:1fr;align-items:start;gap:8px 0;margin-top:12px;padding:12px;border:1px solid #536b82;background:#111a26">
<style>
#alwaysVoicePanel .lazy-switch{display:grid;grid-template-columns:180px minmax(0,1fr);align-items:center;column-gap:12px;width:100%;min-height:38px;cursor:pointer;user-select:none}@media(max-width:640px){#alwaysVoicePanel .lazy-switch{grid-template-columns:64px minmax(0,1fr)}}
#alwaysVoicePanel .lazy-switch input{position:absolute;opacity:0;width:1px;height:1px}
#alwaysVoicePanel .lazy-track{position:relative;display:inline-block;width:48px;height:26px;flex:0 0 48px;border-radius:16px;background:#b42332;border:1px solid #d15b67;transition:background .18s ease}
#alwaysVoicePanel .lazy-track:after{content:"";position:absolute;left:3px;top:3px;width:18px;height:18px;border-radius:50%;background:#319cff;box-shadow:0 1px 4px #0008;transition:transform .18s ease}
#alwaysVoicePanel .lazy-switch input:checked+.lazy-track{background:#16834a;border-color:#35b879}
#alwaysVoicePanel .lazy-switch input:checked+.lazy-track:after{transform:translateX(22px)}
#alwaysVoicePanel .lazy-switch input:focus-visible+.lazy-track{outline:2px solid #8bc8ff;outline-offset:3px}
#alwaysVoicePanel .lazy-switch input:disabled+.lazy-track{opacity:.55;cursor:wait}
#alwaysVoicePanel .lazy-switch strong{font-size:13px}
#alwaysVoicePanel .lazy-switch small{display:block;color:#aab8c8;font-size:11px}
</style>
<label class="lazy-switch"><input id="alwaysVoiceToggle" type="checkbox" role="switch"><span class="lazy-track" aria-hidden="true"></span><span><strong>Always-on voice chat</strong><small>Open microphone · local/offline</small></span></label>
<label class="lazy-switch"><input id="echoCancellationToggle" type="checkbox" role="switch" checked><span class="lazy-track" aria-hidden="true"></span><span><strong>Echo cancellation</strong><small>Remove LAZY's speaker audio</small></span></label>
<label class="lazy-switch"><input id="noiseSuppressionToggle" type="checkbox" role="switch" checked><span class="lazy-track" aria-hidden="true"></span><span><strong>Noise suppression</strong><small>Reduce background noise</small></span></label>
<div id="alwaysVoiceStatus" class="muted" style="margin-top:6px">Local voice ready. No audio recordings are stored.</div>
<div class="muted" style="margin-top:6px">Short in-memory buffers only: up to 0.5 seconds for AEC capture and 120 ms of cleaned audio. No audio cache files are written.</div>
<div class="muted" style="margin-top:6px">Talk over LAZY to interrupt him. He pauses and waits until you finish.</div>
<div class="muted" style="margin-top:6px">Voice commands: start recording, stop recording, cancel recording, run task, stop task, refresh screen preview, expand task diagnostics, copy task diagnostics, paste clipboard, check for updates, install update and restart, turn voice replies on or off.</div>
<div class="muted" style="margin-top:6px">Voice state / response timer: <span id="alwaysVoiceCountdown" aria-live="polite" style="font-weight:600;font-variant-numeric:tabular-nums">Listening — speak when ready</span></div>
</div>
<script>
(()=>{
 const toggle=document.getElementById('alwaysVoiceToggle'), echoToggle=document.getElementById('echoCancellationToggle'), noiseToggle=document.getElementById('noiseSuppressionToggle'), status=document.getElementById('alwaysVoiceStatus'), countdown=document.getElementById('alwaysVoiceCountdown');
 if(!toggle||!status)return;
 const SPEECH_END_SILENCE_MS=3000;
 let sequence=0, pollTimer=null, speechTimer=null, speechDeadline=0, pendingSpeech=[], lastCommand='', lastCommandAt=0;
 function setVoicePhase(phase){countdown.textContent=phase}
 window.setAlwaysVoicePhase=setVoicePhase;
 async function post(url,data={}){const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});const d=await r.json();if(!r.ok)throw Error(d.detail||'Request failed');return d}
 function armSpeechTimer(){if(speechTimer)clearInterval(speechTimer);speechDeadline=Date.now()+SPEECH_END_SILENCE_MS;countdown.textContent='Listening · reply in 3…';speechTimer=setInterval(async()=>{const remaining=speechDeadline-Date.now();const seconds=Math.max(0,Math.ceil(remaining/1000));countdown.textContent=seconds>0?('Listening · reply in '+seconds+'…'):'Processing your message…';if(remaining<=0){clearInterval(speechTimer);speechTimer=null;const utterance=pendingSpeech.join(' ').trim();pendingSpeech=[];speechDeadline=0;if(utterance){await command(utterance);if(!speechTimer&&countdown.textContent==='Processing your message…')setVoicePhase('Listening — speak when ready')}else setVoicePhase('Listening — speak when ready')}},100)}
 function queueSpeech(raw){if(!raw||!raw.trim())return;pendingSpeech.push(raw.trim());let size=pendingSpeech.reduce((n,x)=>n+x.length,0);while(size>4000&&pendingSpeech.length){size-=pendingSpeech.shift().length}if(pendingSpeech.length>32)pendingSpeech=pendingSpeech.slice(-32);if(!speechTimer)armSpeechTimer()}
 function noteSpeechActivity(){armSpeechTimer()}
 async function enable(on){try{const d=await post('/api/voice/always-on',{enabled:on});status.textContent=d.message||'Microphone state changed.';if(on)poll();else{if(pollTimer)clearTimeout(pollTimer);if(speechTimer)clearInterval(speechTimer);pollTimer=null;speechTimer=null;speechDeadline=0;pendingSpeech=[];countdown.textContent=''}}catch(e){toggle.checked=false;status.textContent=e.message}}
 toggle.addEventListener('change',()=>enable(toggle.checked));
 async function saveAudioSettings(){try{echoToggle.disabled=true;noiseToggle.disabled=true;const d=await post('/api/voice/settings',{aec_enabled:echoToggle.checked,noise_suppression_enabled:noiseToggle.checked});status.textContent=d.message||'Audio settings saved.';if(d.restart&&toggle.checked){if(pollTimer)clearTimeout(pollTimer);pollTimer=null;pendingSpeech=[];if(speechTimer)clearInterval(speechTimer);speechTimer=null;speechDeadline=0;countdown.textContent='Restarting microphone…';sequence=0;poll()}}catch(e){status.textContent=e.message;await loadAudioSettings(false)}finally{echoToggle.disabled=false;noiseToggle.disabled=false}}
 async function loadAudioSettings(startPolling=true){try{const r=await fetch('/api/voice/settings');const d=await r.json();if(!r.ok)throw Error(d.detail||'Could not load voice settings');echoToggle.checked=!!d.aec_enabled;noiseToggle.checked=!!d.noise_suppression_enabled;toggle.checked=d.state==='listening'||d.state==='starting';if(toggle.checked&&startPolling)poll()}catch(e){status.textContent=e.message}}
 echoToggle.addEventListener('change',saveAudioSettings);noiseToggle.addEventListener('change',saveAudioSettings);
 loadAudioSettings();
 async function command(raw){
  const t=raw.toLowerCase().replace(/[^a-z0-9 ]/g,' ').replace(/\s+/g,' ').trim();
  if(!t||(t===lastCommand&&Date.now()-lastCommandAt<1200))return;lastCommand=t;lastCommandAt=Date.now();status.textContent='Heard: '+raw;
  if(/^(continue|carry on|go on|keep going|finish that|finish your answer)$/.test(t)){const d=await post('/api/voice/continue');status.textContent=d.status==='spoken'?'Continuing the interrupted reply.':'There is no interrupted reply waiting to continue.';return}
  if(/^(stop|stop talking|stop speaking|be quiet|stay quiet)$/.test(t)){await post('/api/voice/discard-interrupted');status.textContent='Okay. I will stay quiet until you speak again.';return}
  if(/^(start|begin) (the )?(microphone|recording|dictation)$/.test(t)){await post('/api/voice/start');status.textContent='Recording started.';return}
  if(/^(stop|finish|end) (the )?(recording|dictation)$/.test(t)){if(typeof finishDictation==='function')await finishDictation();return}
  if(/^(cancel|discard) (the )?(recording|dictation)$/.test(t)){if(typeof cancelDictation==='function')await cancelDictation();return}
  if(/^(run|start|execute) (the )?(desktop )?task$/.test(t)){if(pendingDesktopTask)await confirmDesktopTask(true);else if(typeof start==='function')await start();return}
  if(/^(stop|cancel) (the )?(desktop )?task$/.test(t)){if(typeof stop==='function')await stop();return}
  if(/^(refresh|update) (the )?(screen|desktop) preview$/.test(t)){if(typeof refresh==='function')await refresh();return}
  if(/^(expand|open|show) (the )?(task )?diagnostics$/.test(t)){const d=document.querySelector('details');if(d)d.open=true;return}
  if(/^(collapse|close|hide) (the )?(task )?diagnostics$/.test(t)){const d=document.querySelector('details');if(d)d.open=false;return}
  if(/^(copy|copy the) (task )?diagnostics( contents)?$/.test(t)){try{const d=await post('/api/voice/copy',{text:document.getElementById('log')?.textContent||''});status.textContent='Diagnostics copied to the Windows clipboard. Say “paste” in the target window.'}catch(e){status.textContent='Could not copy diagnostics: '+e.message}return}
  if(/^(check|check for) updates$/.test(t)){if(typeof checkUpdates==='function')await checkUpdates();return}
  if(/^(install|apply) (the )?(available )?update( and restart)?$/.test(t)){const b=document.getElementById('installUpdate');if(b&&!b.disabled&&confirm('Install the verified update and restart LAZY now?'))await installUpdate();else status.textContent='No available update, or installation cancelled.';return}
  if(/^(turn|switch) (the )?always on microphone on$/.test(t)){toggle.checked=true;await enable(true);return}
  if(/^(turn|switch) (the )?always on microphone off$/.test(t)||t==='stop listening'){toggle.checked=false;await enable(false);return}
  if(/^(yes|yes run it|yes run desktop task|go ahead|do it)$/.test(t)&&pendingDesktopTask){await confirmDesktopTask(true);return}
  if(/^(no|no thanks|no just chat|cancel task)$/.test(t)&&pendingDesktopTask){await confirmDesktopTask(false);return}
  if(/^(add (this|that|last) (message )?to task)$/.test(t)){const last=chatHistory.filter(m=>m.role==='user').at(-1);if(last){document.getElementById('task').value=last.content;document.getElementById('status').textContent='Last message added to the task box. Review it before starting.'}return}
  if(/^(send|submit) (that|message)$/.test(t)){if(typeof sendChat==='function')await sendChat();return}
  if(/^(paste|paste clipboard|paste it|paste diagnostics)$/.test(t)){await post('/api/voice/paste');status.textContent='Pasted clipboard contents into the active window.';return}
  if(/^(turn|switch) (voice replies|spoken replies) on$/.test(t)){if(!voiceReplies&&typeof toggleSpeech==='function')toggleSpeech();return}
  if(/^(turn|switch) (voice replies|spoken replies) off$/.test(t)){if(voiceReplies&&typeof toggleSpeech==='function')toggleSpeech();return}
  if(/^(clear|reset) (the )?(conversation|chat)$/.test(t)){if(confirm('Clear this conversation?')){document.getElementById('chatlog').innerHTML='';chatHistory=[];pendingDesktopTask=null;pendingDesktopConfirmationId=null}return}
  // Unmatched speech is conversation only; it never directly executes a desktop task.
  if(typeof sendChat==='function')await sendChat(raw);
 }
 async function poll(){if(!toggle.checked)return;try{const r=await fetch('/api/voice/always-on/events?after='+sequence);const d=await r.json();if(!r.ok)throw Error(d.detail||'Voice polling failed');for(const e of d.events||[]){sequence=e.sequence;if(e.type==='speech_activity')noteSpeechActivity();else if(e.type==='barge_in'){noteSpeechActivity();status.textContent='You interrupted LAZY. Listening to you…'}else queueSpeech(e.text)}if(d.state==='error'){toggle.checked=false;status.textContent=d.message;return}else if(!pendingSpeech.length)status.textContent=d.message||'Listening locally.'}catch(e){status.textContent=e.message}pollTimer=setTimeout(poll,350)}
 window.addEventListener('beforeunload',()=>{if(pollTimer)clearTimeout(pollTimer);if(speechTimer)clearInterval(speechTimer);if(toggle.checked)navigator.sendBeacon('/api/voice/always-on',new Blob([JSON.stringify({enabled:false})],{type:'application/json'}))});
})();
</script>
"""
        body = body.replace(marker, ui.encode("utf-8") + marker, 1)
        headers = dict(response.headers)
        headers.pop("content-length", None)
        headers.pop("content-encoding", None)
        return Response(body, status_code=response.status_code, headers=headers, media_type=response.media_type)

    @app.on_event("shutdown")
    def stop_continuous_voice():
        listener.shutdown()
    return listener


OLLAMA_URL=os.getenv("OLLAMA_URL","http://127.0.0.1:11434").rstrip("/")
VISION_MODEL=os.getenv("VISION_MODEL","qwen2.5vl:3b")
CHAT_MODEL=os.getenv("CHAT_MODEL","qwen2.5:3b")
CHAT_SYSTEM_PROMPT=("You are LAZY, a helpful local conversational assistant. Return only a valid JSON object with exactly two keys: reply (string) and desktop_task (string or null). "
"For the latest user message, set desktop_task to the exact latest user message when it clearly and explicitly asks you to perform an action on this Windows desktop, such as opening an application, navigating a browser, typing text, or interacting with the desktop. Preserve the wording and any quoted text exactly; do not invent extra actions. "
"Set desktop_task to null for questions, explanations, recommendations, brainstorming, ordinary writing requests, or vague/ambiguous mentions that do not explicitly ask for a desktop action. "
"When desktop_task is not null, reply naturally and ask: Would you like me to run that as a desktop task? Never claim the task has already been performed. A desktop task is only started after the user confirms. Conversation itself is never permission to control the desktop.")
app=FastAPI(title="LAZY 6.0 Autonomous Assistant",version="6.0.21")
agent=AgentController(OLLAMA_URL,VISION_MODEL)
voice=VoiceEngine(on_stop=agent.stop)
install_voice_controls(app, voice)

def require_local(request: Request):
    host=request.client.host if request.client else ""
    if host not in {"127.0.0.1","::1","localhost","testclient"}:
        raise HTTPException(status_code=403,detail="LAZY desktop control is local-PC only.")

@app.get("/health")
async def health(): return {"status":"ok","version":app.version}

@app.get("/api/update/check")
async def update_check(request: Request):
    require_local(request)
    try:
        return await asyncio.to_thread(check_for_updates, app.version)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not check GitHub for updates: {exc}") from exc

@app.post("/api/update/install")
async def update_install(request: Request):
    require_local(request)
    try:
        result = await asyncio.to_thread(stage_update_and_restart, app.version, os.getpid())
        # The detached updater waits for this server process to exit before
        # replacing files, then starts run_windows.bat again.
        agent.stop()
        voice.shutdown()
        threading.Timer(1.5, os._exit, args=(0,)).start()
        return result
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not prepare the update: {exc}") from exc


@app.get("/",response_class=HTMLResponse)
async def home():
    html = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>LAZY 6.0</title><style>
*{box-sizing:border-box}body{font:15px system-ui;background:#10151e;color:#eef;margin:0;padding:clamp(12px,1.6vw,28px);width:100%;max-width:none;min-height:100vh}h1{margin:0 0 4px}small,.muted{color:#aab8c8}.layout{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(340px,.85fr);gap:clamp(12px,1.4vw,22px);margin-top:16px;align-items:start}.panel{background:#182230;border:1px solid #39495d;padding:16px;min-width:0}.chatlog{height:clamp(260px,calc(100vh - 390px),560px);min-height:260px;overflow:auto;background:#111a26;border:1px solid #39495d;padding:12px}.message{padding:11px 13px;margin:0 0 10px;white-space:pre-wrap;overflow-wrap:anywhere;border:1px solid #34465b}.user{background:#24364b}.assistant{background:#1b2938}.who{font-size:12px;color:#aab8c8;margin-bottom:4px}button,input,textarea{font:inherit;color:#eef;background:#25364a;border:1px solid #566b82;border-radius:0;padding:10px}button{cursor:pointer}button:hover{background:#344a63}input,textarea{width:100%;background:#111a26}textarea{resize:vertical;min-height:72px}.chatentry{display:flex;gap:8px;margin-top:10px}.chatentry textarea{flex:1}.chatentry button{min-width:84px}.taskinput{margin:10px 0}.taskbuttons{display:flex;gap:8px;flex-wrap:wrap}.status{padding:10px;background:#111a26;margin:10px 0}.chat-actions{margin-top:7px}.chat-actions button{font-size:12px;padding:5px 8px}.screen{width:100%;margin-top:10px;border:1px solid #53657b}.screen-placeholder{display:flex;align-items:center;gap:9px;width:100%;min-height:58px;margin-top:10px;padding:12px;border:1px solid #53657b;background:#111a26;color:#aab8c8}.info-icon{display:inline-flex;align-items:center;justify-content:center;flex:0 0 20px;width:20px;height:20px;border:1px solid #91a7bf;border-radius:50%;font-size:13px;font-weight:700;font-style:normal;color:#d6e3f1}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#111a26;padding:10px;font-size:12px}@media(max-width:760px){.layout{grid-template-columns:1fr}#alwaysVoicePanel{grid-template-columns:1fr!important}.chatlog{height:45vh}}
/* Compact single-screen desktop layout */
html,body{height:100%;overflow:hidden}
body{padding:10px 14px;display:flex;flex-direction:column;min-height:0}
h1{font-size:22px;line-height:1.15}
body>.muted{font-size:12px;line-height:1.25}
body>.taskbuttons{margin-top:7px!important;gap:6px;align-items:center}
body>.taskbuttons button{padding:6px 9px;font-size:12px}
.layout{flex:1;min-height:0;height:calc(100dvh - 132px);margin-top:9px;gap:10px;align-items:stretch}
.panel{min-height:0;height:100%;padding:10px;display:flex;flex-direction:column;gap:5px}
.panel h2{font-size:16px;margin:0 0 3px}
.chatlog{flex:1;min-height:0;height:auto;max-height:none;padding:7px;overscroll-behavior:contain}
.message{font-size:13px;line-height:1.32;padding:6px 9px;margin-bottom:5px}
.who{font-size:10px;margin-bottom:2px}
.chat-actions{margin-top:4px}
.chat-actions button{font-size:11px;padding:4px 6px}
.chatentry{gap:6px;margin-top:6px;flex:0 0 auto}
.chatentry textarea{min-height:42px;max-height:68px;padding:6px 8px;font-size:13px}
.chatentry button{min-width:64px;padding:6px 9px}
.panel>.taskbuttons{gap:5px}
.panel>.taskbuttons button{padding:6px 8px;font-size:12px}
.panel>.muted{font-size:12px;line-height:1.3}
#voice{margin-top:4px!important}
.taskinput{margin:4px 0;min-height:64px;max-height:100px;padding:7px 9px;font-size:13px}
.status{padding:7px;margin:5px 0;font-size:12px}
.screen{max-height:25vh;object-fit:contain;margin-top:5px}
.screen-placeholder{min-height:38px;margin-top:5px;padding:7px;font-size:12px}
.panel details{margin-top:5px!important}
.panel pre{max-height:72px;overflow:auto;margin:5px 0;padding:6px}
@media(max-width:760px){
 html,body{height:auto;min-height:100%;overflow:auto}
 body{display:block;padding:10px}
 .layout{display:grid;grid-template-columns:1fr;height:auto;min-height:0;margin-top:10px}
 .panel{height:auto;min-height:0}
 .chatlog{flex:none;height:42vh;min-height:180px;max-height:360px}
 .screen{max-height:32vh}
}
@media(max-height:620px) and (min-width:761px){
 body{padding:7px 10px}
 .layout{height:calc(100dvh - 112px);margin-top:6px;gap:7px}
 .panel{padding:7px;gap:3px}
 .message{padding:4px 7px;margin-bottom:3px}
 .chatentry textarea{min-height:36px}
 .taskinput{min-height:48px}
 .screen{max-height:18vh}
}
</style></head><body><h1>LAZY 6.0 <small>Development</small></h1><div class="muted">Talk naturally first. Desktop actions only happen when you explicitly start a task.</div><div class="taskbuttons" style="margin-top:12px"><button id="checkUpdates">Check for updates</button><button id="installUpdate" disabled>Install update &amp; restart</button><span id="updateStatus" class="muted">Updates are checked manually.</span></div><div class="layout">
<section class="panel"><h2>Conversation</h2><div id="chatlog" class="chatlog" aria-live="polite"><div class="message assistant"><div class="who">LAZY</div>Hello! I'm ready to chat. You can type or use the microphone. Nothing in this conversation will operate your desktop unless you add it as a task and start it.</div></div>
<div class="chatentry"><textarea id="chatInput" rows="2" placeholder="Message LAZY… (Enter to send, Shift+Enter for a new line)"></textarea><button id="sendChatButton" type="button">Send</button></div>
<div class="taskbuttons" style="margin-top:8px"><button onclick="listen()">Start microphone</button><button onclick="finishDictation()">Finish speaking</button><button onclick="cancelDictation()">Cancel recording</button><button id="speech" onclick="toggleSpeech()">Voice replies: on</button></div><div id="voice" class="muted" style="margin-top:8px">Offline microphone ready. Dictation goes into the conversation.</div></section>
<section class="panel"><h2>Desktop task</h2><p class="muted">Only put instructions here when you want LAZY to operate the desktop.</p><textarea id="task" class="taskinput" rows="4" placeholder="A task you explicitly want LAZY to perform…"></textarea><div class="taskbuttons"><button onclick="start()">Start task</button><button onclick="stop()">STOP</button></div><div id="status" class="status">Desktop control is idle.</div><button onclick="refresh()">Refresh screen preview</button><div id="screenPlaceholder" class="screen-placeholder" role="status"><span class="info-icon" aria-hidden="true">i</span><span>Desktop preview appears when refreshed.</span></div><img id="screen" class="screen" alt="Desktop screen preview" hidden><details style="margin-top:12px"><summary>Task diagnostics</summary><pre id="log"></pre></details></section>
</div><script>
async function api(p,b){let r=await fetch(p,{method:b?'POST':'GET',headers:{'Content-Type':'application/json'},body:b?JSON.stringify(b):undefined});let d=await r.json();if(!r.ok)throw Error(d.detail||'Request failed');return d}
let voiceReplies=true,chatHistory=[],lastTranscript='',pendingDesktopTask=null,pendingDesktopConfirmationId=null;
let availableUpdate=false;
async function checkUpdates(){const check=document.getElementById('checkUpdates'),install=document.getElementById('installUpdate'),status=document.getElementById('updateStatus');check.disabled=true;install.disabled=true;status.textContent='Checking GitHub for updates…';try{const d=await api('/api/update/check');availableUpdate=!!d.update_available;install.disabled=!availableUpdate;status.textContent=availableUpdate?('Update '+d.latest_version+' is available. '+(d.notes||'')):'LAZY is up to date ('+d.current_version+').'}catch(e){status.textContent='Update check failed: '+e.message}finally{check.disabled=false}}
async function installUpdate(){if(!availableUpdate)return;const check=document.getElementById('checkUpdates'),install=document.getElementById('installUpdate'),status=document.getElementById('updateStatus');check.disabled=true;install.disabled=true;status.textContent='Downloading and verifying update… LAZY will restart automatically.';try{const d=await api('/api/update/install',{});status.textContent=d.message||'LAZY is restarting to install the update.'}catch(e){status.textContent='Update failed: '+e.message;check.disabled=false;install.disabled=false}}
document.getElementById('checkUpdates').addEventListener('click',checkUpdates);
document.getElementById('installUpdate').addEventListener('click',installUpdate);
function addMessage(role,content,taskText=null,confirmationId=null){let box=document.createElement('div');box.className='message '+role;let who=document.createElement('div');who.className='who';who.textContent=role==='user'?'You':'LAZY';let body=document.createElement('div');body.textContent=content;box.append(who,body);if(role==='user'){let actions=document.createElement('div');actions.className='chat-actions';let b=document.createElement('button');b.textContent='Add this message to task';b.onclick=()=>{document.getElementById('task').value=content;document.getElementById('task').focus();document.getElementById('status').textContent='Message copied to task. Review it, then press Start task when ready.'};actions.append(b);box.append(actions)}if(role==='assistant'&&taskText){pendingDesktopTask=taskText;pendingDesktopConfirmationId=confirmationId;let actions=document.createElement('div');actions.className='chat-actions';let yes=document.createElement('button');yes.textContent='Yes, run desktop task';yes.onclick=()=>confirmDesktopTask(true);let no=document.createElement('button');no.textContent='No, just chat';no.onclick=()=>confirmDesktopTask(false);actions.append(yes,no);box.append(actions)}const log=document.getElementById('chatlog');log.append(box);while(log.querySelectorAll('.message').length>6){log.querySelector('.message')?.remove()}log.scrollTop=log.scrollHeight}
async function confirmDesktopTask(approved){let task=pendingDesktopTask,confirmationId=pendingDesktopConfirmationId;pendingDesktopTask=null;pendingDesktopConfirmationId=null;if(!task)return;if(!approved){if(confirmationId)try{await api('/api/agent/approval/cancel',{confirmation_id:confirmationId})}catch(e){}addMessage('assistant','Okay. I will leave the desktop alone.');return}if(!confirmationId){document.getElementById('status').textContent='This confirmation has expired. Please request the task again.';return}try{let approval=await api('/api/agent/approval/confirm',{confirmation_id:confirmationId});await startApprovedTask(task,approval.approval_token)}catch(e){document.getElementById('status').textContent=e.message}}
function isYes(text){return /^(yes|yeah|yep|sure|do it|run it|go ahead|please do|okay|ok)[.!\\s]*$/i.test(text.trim())}
function isNo(text){return /^(no|no thanks|not now|cancel|leave it|just chat)[.!\\s]*$/i.test(text.trim())}
function historyWithinLimits(messages){return messages.length<=40&&messages.reduce((total,item)=>total+item.content.length,0)<=12000}
function prepareChatHistory(message){let next=[...chatHistory,{role:'user',content:message}];if(historyWithinLimits(next))return next;let trimmed=[...next],removed=0;while(!historyWithinLimits(trimmed)){trimmed.shift();removed++}if(!confirm('This conversation has reached LAZY’s local chat limit. To continue, LAZY needs to remove '+removed+' older message(s) from the model context. They will remain visible in the chat window, but the local model will no longer receive them. Do you want to continue?'))return null;return trimmed}
let chatSending=false;
async function sendChat(text){let input=document.getElementById('chatInput'),fromInput=text===undefined;if(chatSending)return 'already-sending';if(fromInput){if(speechTimer)clearInterval(speechTimer);speechTimer=null;speechDeadline=0;pendingSpeech=[];countdown.textContent=''}let message=(text??input.value).trim();if(!message)return 'empty';if(document.getElementById('alwaysVoiceToggle')?.checked)window.setAlwaysVoicePhase?.('Processing your message…');if(pendingDesktopTask&&isYes(message)){if(fromInput)input.value='';addMessage('user',message);await confirmDesktopTask(true);return 'confirmed'}if(pendingDesktopTask&&isNo(message)){if(fromInput)input.value='';addMessage('user',message);await confirmDesktopTask(false);return 'declined'}if(pendingDesktopTask){pendingDesktopTask=null;pendingDesktopConfirmationId=null}let previousHistory=[...chatHistory],nextHistory=prepareChatHistory(message);if(!nextHistory)return 'history-clear-declined';chatSending=true;let sendButton=document.getElementById('sendChatButton');input.disabled=true;if(sendButton)sendButton.disabled=true;chatHistory=nextHistory;addMessage('user',message);try{let d=await api('/api/chat',{messages:chatHistory});chatHistory.push({role:'assistant',content:d.reply});addMessage('assistant',d.reply,d.desktop_task||null,d.confirmation_id||null);if(fromInput)input.value='';if(voiceReplies){if(document.getElementById('alwaysVoiceToggle')?.checked)window.setAlwaysVoicePhase?.('Speaking…');try{await api('/api/voice/speak',{text:d.reply.slice(0,5000)})}catch(e){document.getElementById('voice').textContent=e.message}}return d.desktop_task?'confirmation-pending':'sent'}catch(e){chatHistory=previousHistory;if(fromInput)input.value=message;addMessage('assistant','I could not reach the local chat model: '+e.message);return 'error'}finally{chatSending=false;input.disabled=false;if(sendButton)sendButton.disabled=false;input.focus();if(document.getElementById('alwaysVoiceToggle')?.checked&&!speechTimer&&!pendingSpeech.length)window.setAlwaysVoicePhase?.('Listening — speak when ready')}}
document.getElementById('chatInput').addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();sendChat()}});
document.getElementById('sendChatButton').addEventListener('click',()=>sendChat());
function toggleSpeech(){voiceReplies=!voiceReplies;document.getElementById('speech').textContent=voiceReplies?'Voice replies: on':'Voice replies: off'}
async function listen(){try{await api('/api/voice/start',{});document.getElementById('voice').textContent='Listening locally. Speak naturally, then select Finish speaking.'}catch(e){document.getElementById('voice').textContent=e.message}}
async function finishDictation(){try{let d=await api('/api/voice/stop',{});let transcript=(d.transcript||'').trim();if(d.agent){document.getElementById('voice').textContent='Stop command received.';document.getElementById('status').textContent='Stop requested.'}else if(transcript){document.getElementById('voice').textContent='Recognised. Sending to conversation…';let outcome=await sendChat(transcript);document.getElementById('voice').textContent=outcome==='confirmation-pending'?'Request sent. Say “yes” to run it as a desktop task, or choose No in the conversation.':outcome==='confirmed'?'Confirmation received. Desktop task started.':outcome==='declined'?'Okay, desktop task cancelled.':'Voice message sent to conversation.'}else{document.getElementById('voice').textContent=d.message||'No speech detected.'}}catch(e){document.getElementById('voice').textContent=e.message}}
async function cancelDictation(){try{await api('/api/voice/cancel',{});document.getElementById('voice').textContent='Dictation cancelled.'}catch(e){document.getElementById('voice').textContent=e.message}}
async function start(){let task=document.getElementById('task').value.trim();if(!task){document.getElementById('status').textContent='Add an instruction to the task box first.';return}if(pendingDesktopTask){document.getElementById('status').textContent='Please approve or decline the pending task in the conversation first.';return}await sendChat(task)}
async function startApprovedTask(task,token){try{document.getElementById('task').value=task;document.getElementById('status').textContent='Confirmation received. Starting the desktop task…';await api('/api/agent/start',{task,approval_token:token});document.getElementById('status').textContent='Task started';poll()}catch(e){document.getElementById('status').textContent=e.message}}
async function stop(){try{await api('/api/agent/stop',{});document.getElementById('status').textContent='Stop requested'}catch(e){document.getElementById('status').textContent=e.message}}
async function refresh(){try{let d=await api('/api/desktop/screen');let screen=document.getElementById('screen');screen.src='data:image/jpeg;base64,'+d.image;screen.hidden=false;document.getElementById('screenPlaceholder').hidden=true}catch(e){document.getElementById('status').textContent=e.message}}
async function poll(){try{let d=await api('/api/agent/status');document.getElementById('status').textContent=d.state+' — '+d.message;document.getElementById('log').textContent=JSON.stringify(d,null,2);if(d.state==='running'||d.state==='stopping'){await refresh();setTimeout(poll,900)}else await refresh()}catch(e){document.getElementById('status').textContent=e.message}}
document.addEventListener('keydown',e=>{if(e.key==='Escape')stop()});
</script></body></html>"""
    return html.replace("LAZY 6.0", f"LAZY {app.version}")

AGENT_APPROVAL_TTL_SECONDS = 120
_pending_agent_confirmations = {}
_pending_agent_approvals = {}
_agent_approval_lock = threading.Lock()


def _prune_agent_approvals(now):
    for store in (_pending_agent_confirmations, _pending_agent_approvals):
        expired = [key for key, value in store.items() if value["expires_at"] <= now]
        for key in expired:
            store.pop(key, None)


def issue_agent_confirmation(task: str) -> str:
    """Create a pending confirmation challenge without authorizing execution."""
    confirmation_id = secrets.token_urlsafe(32)
    now = time.monotonic()
    with _agent_approval_lock:
        _prune_agent_approvals(now)
        while len(_pending_agent_confirmations) >= 32:
            _pending_agent_confirmations.pop(next(iter(_pending_agent_confirmations)))
        _pending_agent_confirmations[confirmation_id] = {
            "task": task,
            "expires_at": now + AGENT_APPROVAL_TTL_SECONDS,
        }
    return confirmation_id


def confirm_agent_approval(confirmation_id: str):
    """Exchange one explicitly confirmed challenge for a one-time execution token."""
    if not isinstance(confirmation_id, str) or not confirmation_id:
        return None
    now = time.monotonic()
    with _agent_approval_lock:
        _prune_agent_approvals(now)
        challenge = _pending_agent_confirmations.pop(confirmation_id, None)
        if not challenge or now >= challenge["expires_at"]:
            return None
        token = secrets.token_urlsafe(32)
        while len(_pending_agent_approvals) >= 32:
            _pending_agent_approvals.pop(next(iter(_pending_agent_approvals)))
        _pending_agent_approvals[token] = {
            "task": challenge["task"],
            "expires_at": now + AGENT_APPROVAL_TTL_SECONDS,
        }
    return token


def consume_agent_approval(token: str, task: str) -> bool:
    """Atomically consume an approval; tokens cannot be reused or transferred."""
    if not isinstance(token, str) or not token or not isinstance(task, str):
        return False
    now = time.monotonic()
    with _agent_approval_lock:
        _prune_agent_approvals(now)
        approval = _pending_agent_approvals.pop(token, None)
    return bool(
        approval
        and now < approval["expires_at"]
        and secrets.compare_digest(approval["task"], task)
    )


def revoke_agent_confirmation(confirmation_id: str) -> None:
    if not isinstance(confirmation_id, str) or not confirmation_id:
        return
    with _agent_approval_lock:
        _pending_agent_confirmations.pop(confirmation_id, None)


def clear_pending_agent_approvals() -> None:
    with _agent_approval_lock:
        _pending_agent_confirmations.clear()
        _pending_agent_approvals.clear()


@app.post("/api/chat")
async def chat(request: Request,payload: dict):
    require_local(request)
    messages=payload.get("messages")
    if not isinstance(messages,list) or not messages or len(messages)>40:
        raise HTTPException(422,detail="Messages must be a non-empty list of at most 40 entries.")
    safe=[]
    total=0
    for item in messages:
        if not isinstance(item,dict) or item.get("role") not in {"user","assistant"} or not isinstance(item.get("content"),str):
            raise HTTPException(422,detail="Each message must have a user/assistant role and text content.")
        content=item["content"].strip()
        if not content or len(content)>4000: raise HTTPException(422,detail="Each message must contain 1–4,000 characters.")
        total+=len(content)
        safe.append({"role":item["role"],"content":content})
    if total>12000: raise HTTPException(422,detail="Conversation context is too large; start a new conversation.")
    clear_pending_agent_approvals()
    voice.discard_interrupted_remainder()
    try:
        async with httpx.AsyncClient(timeout=90.0) as client:
            response=await client.post(OLLAMA_URL+"/api/chat",json={"model":CHAT_MODEL,"stream":False,"format":"json","messages":[{"role":"system","content":CHAT_SYSTEM_PROMPT},*safe]})
            response.raise_for_status()
            data=response.json()
        raw=data.get("message",{}).get("content","").strip()
        if not raw: raise ValueError("The chat model returned an empty reply.")
        try:
            structured=json.loads(raw)
        except json.JSONDecodeError:
            structured={"reply":raw,"desktop_task":None}
        reply=structured.get("reply") if isinstance(structured,dict) else None
        task=structured.get("desktop_task") if isinstance(structured,dict) else None
        if not isinstance(reply,str) or not reply.strip(): raise ValueError("The chat model returned an invalid reply.")
        if not isinstance(task,str) or not task.strip() or len(task)>2000: task=None
        task = task.strip() if task else None
        confirmation_id = issue_agent_confirmation(task) if task else None
        return {"reply":reply.strip(),"desktop_task":task,"confirmation_id":confirmation_id,"model":CHAT_MODEL}
    except httpx.HTTPStatusError as exc:
        upstream_detail = (exc.response.text or "").strip()[:600]
        if not upstream_detail:
            upstream_detail = exc.response.reason_phrase or "No response details were supplied."
        raise HTTPException(
            503,
            detail=(
                f"Local Ollama returned HTTP {exc.response.status_code} for chat model "
                f"'{CHAT_MODEL}': {upstream_detail}"
            ),
        ) from exc
    except httpx.ConnectError as exc:
        raise HTTPException(
            503,
            detail=(
                f"LAZY cannot connect to local Ollama at {OLLAMA_URL}. "
                f"Start Ollama and check that it is listening locally. Details: {exc}"
            ),
        ) from exc
    except httpx.TimeoutException as exc:
        raise HTTPException(
            503,
            detail=f"Local Ollama timed out while loading or answering with '{CHAT_MODEL}': {exc}",
        ) from exc
    except (httpx.HTTPError,ValueError) as exc:
        raise HTTPException(503,detail=f"Local chat model unavailable: {type(exc).__name__}: {exc}") from exc

@app.get("/api/desktop/status")
async def desktop_status(request: Request):
    require_local(request)
    try:return {"available":True,"screen":screen_size(),"mode":"local"}
    except Exception as exc:raise HTTPException(503,detail=str(exc)) from exc

@app.get("/api/desktop/screen")
async def desktop_screen(request: Request):
    require_local(request)
    try:return {"image":capture_screen(),"format":"jpeg"}
    except Exception as exc:raise HTTPException(503,detail=f"Screen capture failed: {exc}") from exc

@app.post("/api/agent/approval/confirm")
async def agent_approval_confirm(request: Request,payload: dict):
    require_local(request)
    token = confirm_agent_approval(payload.get("confirmation_id"))
    if not token:
        raise HTTPException(403,detail="This task confirmation has expired or is no longer pending.")
    return {"approval_token":token}


@app.post("/api/agent/approval/cancel")
async def agent_approval_cancel(request: Request,payload: dict):
    require_local(request)
    revoke_agent_confirmation(payload.get("confirmation_id"))
    return {"status":"cancelled"}


@app.post("/api/agent/start")
async def agent_start(request: Request,payload: dict):
    require_local(request)
    task=payload.get("task")
    if not isinstance(task,str) or not task.strip():
        raise HTTPException(422,detail="Task must contain text.")
    token=payload.get("approval_token")
    if not consume_agent_approval(token,task):
        raise HTTPException(403,detail="A fresh confirmation is required before this desktop task can start.")
    try:return agent.start(task)
    except ValueError as exc:raise HTTPException(422,detail=str(exc)) from exc
    except RuntimeError as exc:raise HTTPException(409,detail=str(exc)) from exc

@app.get("/api/agent/status")
async def agent_status(request: Request):
    require_local(request)
    return agent.status()

@app.post("/api/agent/stop")
async def agent_stop(request: Request):
    require_local(request)
    return agent.stop()

@app.get("/api/voice/status")
async def voice_status(request: Request):
    require_local(request)
    return voice.status()

@app.post("/api/voice/start")
async def voice_start(request: Request):
    require_local(request)
    try: return voice.start()
    except RuntimeError as exc: raise HTTPException(503,detail=str(exc)) from exc

@app.post("/api/voice/stop")
async def voice_stop(request: Request):
    require_local(request)
    result=voice.stop()
    transcript=result.get("transcript","").strip().lower()
    if transcript in {"stop","stop lazy","stop task","cancel","cancel task"}:
        result["agent"]=agent.stop()
        result["transcript"]="Stop command received."
    return result

@app.post("/api/voice/speak")
async def voice_speak(request: Request,payload: dict):
    require_local(request)
    message=payload.get("text")
    if not isinstance(message,str) or not message.strip() or len(message)>5000:
        raise HTTPException(422,detail="Speech text must contain 1–5,000 characters.")
    try:
        await asyncio.to_thread(voice.speak,message)
        return {"status":"spoken"}
    except RuntimeError as exc:
        raise HTTPException(503,detail=str(exc)) from exc

@app.post("/api/voice/continue")
async def voice_continue(request: Request):
    require_local(request)
    remainder = voice.take_interrupted_remainder()
    if not remainder:
        return {"status": "nothing_to_continue"}
    try:
        await asyncio.to_thread(voice.speak, remainder)
        return {"status": "spoken"}
    except RuntimeError as exc:
        raise HTTPException(503, detail=str(exc)) from exc


@app.post("/api/voice/discard-interrupted")
async def voice_discard_interrupted(request: Request):
    require_local(request)
    voice.stop_speaking(preserve_remainder=False)
    voice.discard_interrupted_remainder()
    return {"status": "cleared"}


@app.post("/api/voice/cancel")
async def voice_cancel(request: Request):
    require_local(request)
    return voice.stop(cancel=True)

@app.on_event("shutdown")
def stop_agent():
    agent.stop()
    voice.shutdown()
