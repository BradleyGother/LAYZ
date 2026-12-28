"""LAZY 5.4 — local AI desktop assistant with offline voice controls."""
from __future__ import annotations

import os
import asyncio
import threading
from typing import Literal

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse

from voice_engine import VoiceEngine
from update_manager import check_for_updates, stage_update_and_restart

from desktop_agent import (
    capture_screen, click_screen, launch_app, screen_size, scroll_screen, type_text,
)

load_dotenv()
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")
VISION_MODEL = os.getenv("VISION_MODEL", "qwen2.5vl:3b")
MAX_HISTORY = max(1, int(os.getenv("MAX_HISTORY", "20")))

app = FastAPI(title="LAZY Desktop Assistant", version="5.4.1")
voice = VoiceEngine()
_uvicorn_server = None


def register_server(server) -> None:
    """Register the Uvicorn server so the local UI can request graceful shutdown."""
    global _uvicorn_server
    _uvicorn_server = server


def _request_server_shutdown() -> None:
    server = _uvicorn_server
    if server is not None:
        server.should_exit = True


def require_local(request: Request) -> None:
    host = request.client.host if request.client else ""
    if host not in {"127.0.0.1", "::1", "localhost", "testclient"}:
        raise HTTPException(status_code=403, detail="LAZY desktop access is local-PC only.")


async def ollama_chat(model: str, messages: list[dict]) -> str:
    try:
        async with httpx.AsyncClient(timeout=150.0) as client:
            response = await client.post(
                f"{OLLAMA_URL}/api/chat",
                json={"model": model, "messages": messages, "stream": False},
            )
            response.raise_for_status()
            data = response.json()
    except httpx.TimeoutException as exc:
        raise HTTPException(status_code=504, detail="Ollama timed out.") from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Ollama returned HTTP {exc.response.status_code}.",
        ) from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(
            status_code=502,
            detail="Cannot reach Ollama. Check that it is running.",
        ) from exc
    answer = data.get("message", {}).get("content")
    if not isinstance(answer, str):
        raise HTTPException(status_code=502, detail="Unexpected Ollama response.")
    return answer


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "version": app.version}



@app.get("/api/update/check")
async def update_check(request: Request) -> dict:
    require_local(request)
    try:
        return await asyncio.to_thread(check_for_updates, app.version)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not check GitHub for updates: {exc}") from exc


@app.post("/api/update/install")
async def update_install(request: Request) -> dict:
    require_local(request)
    try:
        result = await asyncio.to_thread(stage_update_and_restart, app.version, os.getpid())
        threading.Timer(1.5, os._exit, args=(0,)).start()
        return result
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not prepare the update: {exc}") from exc


@app.post("/api/shutdown")
async def shutdown_app(request: Request) -> dict:
    """Stop voice capture/playback and gracefully stop the local Uvicorn service."""
    require_local(request)
    voice.shutdown()
    if _uvicorn_server is not None:
        threading.Timer(0.35, _request_server_shutdown).start()
    return {"status": "shutting_down", "message": "LAZY is closing."}


@app.on_event("shutdown")
def shutdown_voice_engine() -> None:
    voice.shutdown()


@app.get("/api/voice/status")
async def voice_status(request: Request) -> dict:
    require_local(request)
    return voice.status()


@app.post("/api/voice/start")
async def voice_start(request: Request) -> dict:
    require_local(request)
    try:
        return voice.start_listening()
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/api/voice/stop")
async def voice_stop(request: Request) -> dict:
    require_local(request)
    return voice.stop_listening()


@app.post("/api/voice/cancel")
async def voice_cancel(request: Request) -> dict:
    require_local(request)
    return voice.cancel_listening()


@app.post("/api/voice/speak")
async def voice_speak(request: Request, payload: dict) -> dict:
    require_local(request)
    message = payload.get("text")
    if not isinstance(message, str) or not message.strip() or len(message) > 5000:
        raise HTTPException(status_code=422, detail="Speech text must contain 1-5,000 characters.")
    try:
        await asyncio.to_thread(voice.speak, message)
        return {"status": "spoken"}
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

@app.get("/", response_class=HTMLResponse)
async def home() -> str:
    return HTML_PAGE


@app.post("/api/chat")
async def chat(payload: dict) -> dict[str, str]:
    message = payload.get("message")
    history = payload.get("history", [])
    if not isinstance(message, str) or not message.strip() or len(message) > 20000:
        raise HTTPException(status_code=422, detail="Enter a message up to 20,000 characters.")
    safe_history = []
    if isinstance(history, list):
        for item in history[-MAX_HISTORY:]:
            if (
                isinstance(item, dict)
                and item.get("role") in {"user", "assistant"}
                and isinstance(item.get("content"), str)
            ):
                safe_history.append({"role": item["role"], "content": item["content"][:20000]})
    safe_history.append({"role": "user", "content": message})
    return {"response": await ollama_chat(OLLAMA_MODEL, safe_history)}


@app.get("/api/desktop/status")
async def desktop_status(request: Request) -> dict:
    require_local(request)
    try:
        return {"available": True, "screen": screen_size(), "apps": [
            "notepad", "calculator", "file explorer", "paint"
        ]}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Desktop unavailable: {exc}") from exc


@app.get("/api/desktop/screen")
async def desktop_screen(request: Request) -> dict[str, str]:
    require_local(request)
    try:
        return {"image": capture_screen(), "format": "jpeg"}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Screen capture failed: {exc}") from exc


@app.post("/api/desktop/launch")
async def desktop_launch(request: Request, payload: dict) -> dict:
    require_local(request)
    try:
        return launch_app(str(payload.get("application", "")))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not open application: {exc}") from exc


@app.post("/api/desktop/click")
async def desktop_click(request: Request, payload: dict) -> dict:
    require_local(request)
    try:
        x, y = int(payload["x"]), int(payload["y"])
        return click_screen(x, y, str(payload.get("button", "left")))
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/desktop/type")
async def desktop_type(request: Request, payload: dict) -> dict:
    require_local(request)
    try:
        return type_text(str(payload.get("text", "")))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/desktop/scroll")
async def desktop_scroll(request: Request, payload: dict) -> dict:
    require_local(request)
    try:
        return scroll_screen(int(payload["amount"]))
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/desktop/ask-screen")
async def ask_screen(request: Request, payload: dict) -> dict[str, str]:
    """Send a one-time screen image to the configured local vision model."""
    require_local(request)
    question = payload.get("question", "Describe what is visible on my screen.")
    if not isinstance(question, str) or not question.strip() or len(question) > 1000:
        raise HTTPException(status_code=422, detail="Enter a question up to 1,000 characters.")
    image = capture_screen()
    answer = await ollama_chat(
        VISION_MODEL,
        [{"role": "user", "content": question, "images": [image]}],
    )
    return {"response": answer}


HTML_PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>LAZY Desktop Assistant 5.4</title>
<style>
:root{color-scheme:dark;font-family:system-ui,sans-serif;background:#0d1118;color:#edf2f9}
*{box-sizing:border-box}body{margin:0;padding:18px}header{max-width:1400px;margin:0 auto 16px}
h1{margin:0;font-size:1.6rem}header p,.muted{color:#9eacbf}
.layout{max-width:1400px;margin:auto;display:grid;grid-template-columns:minmax(0,1.6fr) minmax(300px,.8fr);gap:16px}
.panel{background:#171e29;border:1px solid #303c4d;border-radius:14px;padding:16px;min-width:0}
h2{font-size:1.05rem;margin:0 0 12px}.screen{width:100%;min-height:180px;background:#080b10;border-radius:9px;display:block;object-fit:contain;cursor:crosshair}
.actions,.apps{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}
button{border:0;border-radius:8px;padding:10px 13px;background:#76aef3;color:#081321;font-weight:650;cursor:pointer}
button.secondary{background:#354357;color:#edf2f9}button.danger{background:#a94b55;color:white}
button:disabled{opacity:.5;cursor:wait}
input,textarea{width:100%;background:#0e1520;color:#fff;border:1px solid #435168;border-radius:8px;padding:10px;font:inherit}
textarea{min-height:85px;resize:vertical}.line{display:flex;gap:8px}.line input{flex:1;min-width:0}
.composer-shell{position:relative;display:flex;align-items:center;gap:9px;min-height:56px;padding:7px 8px 7px 12px;background:#252a31;border:1px solid #454b55;border-radius:28px;box-shadow:0 1px 2px #0003}
.composer-shell:focus-within{border-color:#737d8c}
.composer-shell input{flex:1;min-width:0;height:40px;padding:8px 2px;background:transparent;border:0;border-radius:0;outline:0;box-shadow:none;font-size:.98rem}
.composer-shell input:focus{border:0;box-shadow:none}
.composer-button{display:inline-flex;align-items:center;justify-content:center;flex:0 0 40px;width:40px;height:40px;padding:0;border:0;border-radius:50%;background:#3b414a;color:#f5f6f8}
.composer-button:hover{background:#505762}.composer-button:disabled{opacity:.45}
.composer-button svg{width:20px;height:20px;stroke:currentColor;fill:none;stroke-width:1.9;stroke-linecap:round;stroke-linejoin:round}
.composer-send{background:#f5f5f5;color:#17191d}.composer-send:hover{background:#dfe2e6}
.composer-recording{display:none;flex:1;align-items:center;gap:10px;min-width:0}
.composer-recording .recording-label{font-size:.92rem;color:#e8ebef;white-space:nowrap}
.waveform{display:flex;align-items:center;justify-content:center;gap:3px;height:30px;flex:1;min-width:20px}
.waveform i{display:block;width:3px;height:8px;border-radius:4px;background:#e9edf3;animation:wave .8s ease-in-out infinite alternate}
.waveform i:nth-child(2n){animation-delay:.12s}.waveform i:nth-child(3n){animation-delay:.24s}.waveform i:nth-child(4n){animation-delay:.36s}
@keyframes wave{to{height:25px;opacity:.55}}
.composer-shell.is-recording #message,.composer-shell.is-recording #micButton,.composer-shell.is-recording #sendButton{display:none}
.composer-shell.is-recording .composer-recording{display:flex}
.composer-cancel{background:#3b414a;color:#fff}.composer-stop{background:#f5f5f5;color:#17191d}
.composer-shell button{margin:0}
@media(max-width:480px){.composer-shell{gap:6px;padding-left:10px}.composer-button{width:38px;height:38px;flex-basis:38px}.composer-recording .recording-label{font-size:.82rem}}
#chat{height:260px;overflow:auto;display:flex;flex-direction:column;gap:8px;margin-bottom:10px}
.bubble{padding:10px 12px;border-radius:10px;white-space:pre-wrap;overflow-wrap:anywhere;background:#263244}
.user{align-self:flex-end;background:#315f9f}.assistant{align-self:flex-start}
#status{font-size:.88rem;color:#a9b7c9;margin-top:8px}.notice{font-size:.85rem;color:#e8c98b}
@media(max-width:850px){.layout{grid-template-columns:1fr}body{padding:10px}}
</style></head>
<body>
<header><h1>LAZY Desktop Assistant <span class="muted">5.4</span></h1>
<p>Your local AI assistant with offline voice controls. Screen preview is off until you start it.</p><div class="actions"><button id="checkUpdates" class="secondary">Check for updates</button><button id="installUpdate" disabled>Install update &amp; restart</button><button id="closeLazy" class="danger">Close LAZY</button><span id="updateStatus" class="muted">Updates are checked manually.</span></div></header>
<div class="layout">
<section class="panel">
<h2>Live desktop preview</h2>
<img id="screen" class="screen" alt="Your screen preview will appear here">
<div class="actions">
<button id="start">Start screen preview</button>
<button id="pause" class="secondary" disabled>Pause preview</button>
<button id="refresh" class="secondary">Refresh once</button>
</div>
<div class="notice">Screen images stay on this PC and are not sent to the AI unless you choose “Ask about screen”.</div>
<p id="screenStatus" class="muted">Screen preview is off.</p>
<h2>Desktop controls</h2>
<div class="apps">
<button data-app="notepad">Open Notepad</button>
<button data-app="calculator">Open Calculator</button>
<button data-app="file explorer">Open File Explorer</button>
<button data-app="paint">Open Paint</button>
</div>
<p class="muted">Click a position in the preview to click that location on your PC.</p>
<div class="line"><input id="typeText" maxlength="500" placeholder="Type into the active application…">
<button id="typeButton">Type</button></div>
<div class="actions">
<button id="scrollUp" class="secondary">Scroll up</button>
<button id="scrollDown" class="secondary">Scroll down</button>
</div>
</section>
<aside class="panel">
<h2>Talk to LAZY</h2>
<div id="chat" aria-live="polite"><div class="bubble assistant">Hi! I can chat, show your screen when you enable preview, and help with basic desktop tasks.</div></div>
<div id="composer" class="composer-shell">
 <input id="message" placeholder="Message LAZY" aria-label="Message LAZY" autocomplete="off">
 <button id="micButton" class="composer-button" title="Dictate message" aria-label="Dictate message">
  <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="2.5" width="6" height="12" rx="3"></rect><path d="M5.5 10.5v1a6.5 6.5 0 0 0 13 0v-1M12 18v3M8.5 21h7"></path></svg>
 </button>
 <button id="sendButton" class="composer-button composer-send" title="Send message" aria-label="Send message">
  <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 19V5M6 11l6-6 6 6"></path></svg>
 </button>
 <div class="composer-recording" aria-live="polite">
  <button id="cancelDictation" class="composer-button composer-cancel" title="Cancel dictation" aria-label="Cancel dictation">
   <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 6 12 12M18 6 6 18"></path></svg>
  </button>
  <span class="recording-label">Listening</span>
  <span class="waveform" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i></span>
  <button id="stopDictation" class="composer-button composer-stop" title="Finish dictation" aria-label="Finish dictation">
   <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="7" y="7" width="10" height="10" rx="2"></rect></svg>
  </button>
 </div>
</div>
<div class="actions"><button id="voiceOutput" class="secondary">🔊 Voice replies: on</button></div>
<p id="voiceStatus" class="muted">Press the microphone to dictate. Your words will appear in the message box for review before sending.</p>
<h2 style="margin-top:22px">Ask about your screen</h2>
<textarea id="screenQuestion" placeholder="For example: What application is open?"></textarea>
<div class="actions"><button id="askScreen">Capture and analyse screen</button></div>
<p class="muted">This sends one screenshot to your local Qwen vision model through Ollama.</p>
</aside>
</div>
<p id="status" class="muted" style="max-width:1400px;margin:14px auto">Starting…</p>
<script>
const $=id=>document.getElementById(id);
let previewTimer=null, screenSize={width:1,height:1};
async function api(path,body){
 const r=await fetch(path,{method:body?'POST':'GET',headers:{'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined});
 const d=await r.json();if(!r.ok)throw new Error(d.detail||'Request failed');return d;
}
function status(t){$('status').textContent=t}
let availableUpdate=false;
$('checkUpdates').onclick=async()=>{
 $('checkUpdates').disabled=true;$('updateStatus').textContent='Checking GitHub…';
 try{
  const d=await api('/api/update/check');
  availableUpdate=!!d.update_available;
  $('installUpdate').disabled=!availableUpdate;
  $('updateStatus').textContent=availableUpdate?('Update '+d.latest_version+' is available. '+(d.notes||'')):'LAZY is up to date ('+d.current_version+').';
 }catch(e){$('updateStatus').textContent='Update check failed: '+e.message}
 finally{$('checkUpdates').disabled=false}
};
$('installUpdate').onclick=async()=>{
 if(!availableUpdate)return;
 $('installUpdate').disabled=true;$('checkUpdates').disabled=true;
 $('updateStatus').textContent='Downloading update… LAZY will restart automatically.';
 try{
  const d=await api('/api/update/install',{});
  $('updateStatus').textContent=d.message||'Restarting LAZY…';
 }catch(e){$('updateStatus').textContent='Update failed: '+e.message;$('installUpdate').disabled=false;$('checkUpdates').disabled=false}
};
async function refreshScreen(){
 try{
  const d=await api('/api/desktop/screen');
  $('screen').src='data:image/jpeg;base64,'+d.image;
  $('screenStatus').textContent='Preview active — refreshed '+new Date().toLocaleTimeString();
 }catch(e){$('screenStatus').textContent=e.message;stopPreview()}
}
function startPreview(){
 if(previewTimer)return;
 $('start').disabled=true;$('pause').disabled=false;
 refreshScreen();previewTimer=setInterval(refreshScreen,1200);
 $('screenStatus').textContent='Screen preview active.';
}
function stopPreview(){
 if(previewTimer)clearInterval(previewTimer);
 previewTimer=null;$('start').disabled=false;$('pause').disabled=true;
 $('screenStatus').textContent='Screen preview paused.';
}
$('start').onclick=startPreview;$('pause').onclick=stopPreview;
$('refresh').onclick=refreshScreen;
$('screen').addEventListener('click',async e=>{
 if(!previewTimer){status('Start the screen preview before clicking the desktop.');return}
 const r=e.target.getBoundingClientRect();
 const x=Math.round((e.clientX-r.left)/r.width*screenSize.width);
 const y=Math.round((e.clientY-r.top)/r.height*screenSize.height);
 try{await api('/api/desktop/click',{x,y});status('Desktop click sent.')}catch(err){status(err.message)}
});
document.querySelectorAll('[data-app]').forEach(b=>b.onclick=async()=>{
 try{await api('/api/desktop/launch',{application:b.dataset.app});status('Opened '+b.dataset.app);setTimeout(refreshScreen,700)}
 catch(e){status(e.message)}
});
$('typeButton').onclick=async()=>{
 try{await api('/api/desktop/type',{text:$('typeText').value});$('typeText').value='';status('Text typed into the active application.')}
 catch(e){status(e.message)}
};
$('scrollUp').onclick=()=>api('/api/desktop/scroll',{amount:5}).then(()=>status('Scrolled up')).catch(e=>status(e.message));
$('scrollDown').onclick=()=>api('/api/desktop/scroll',{amount:-5}).then(()=>status('Scrolled down')).catch(e=>status(e.message));

const chatHistory=[];
let speakReplies=true, listening=false, lastTranscript='';
function bubble(text,role){
 const n=document.createElement('div');n.className='bubble '+role;n.textContent=text;
 $('chat').appendChild(n);$('chat').scrollTop=$('chat').scrollHeight;
}
function setRecordingUI(active){
 $('composer').classList.toggle('is-recording',active);
 $('micButton').disabled=active;
 listening=active;
}
async function updateVoiceStatus(){
 try{
  const d=await api('/api/voice/status');
  if(d.state==='recognized' && d.transcript){
   if(d.transcript!==lastTranscript){
    lastTranscript=d.transcript;
    $('message').value=d.transcript;
   }
   $('voiceStatus').textContent='Dictation ready — review or edit your message, then send.';
  } else {
   $('voiceStatus').textContent=d.message||d.state;
  }
  if(d.state==='listening' || d.state==='stopping'){
   setRecordingUI(true);
   $('stopDictation').disabled=d.state==='stopping';
   $('voiceStatus').textContent=d.state==='stopping'?'Finishing your last words…':'Listening. Select the stop button when you are finished.';
  } else {
   setRecordingUI(false);
   $('stopDictation').disabled=false;
  }
 }catch(e){$('voiceStatus').textContent='Voice engine: '+e.message;}
}
$('micButton').onclick=async()=>{
 try{
  lastTranscript='';
  await api('/api/voice/start',{});
  setRecordingUI(true);
  $('voiceStatus').textContent='Listening. Select the stop button when you are finished.';
 }catch(e){$('voiceStatus').textContent=e.message;}
};
$('stopDictation').onclick=async()=>{
 $('stopDictation').disabled=true;
 try{
  await api('/api/voice/stop',{});
  await updateVoiceStatus();
 }catch(e){$('voiceStatus').textContent=e.message;$('stopDictation').disabled=false;}
};
$('cancelDictation').onclick=async()=>{
 $('cancelDictation').disabled=true;
 try{
  await api('/api/voice/cancel',{});
  $('message').value='';
  lastTranscript='';
  setRecordingUI(false);
  $('voiceStatus').textContent='Dictation cancelled.';
 }catch(e){$('voiceStatus').textContent='Could not cancel dictation: '+e.message;}
 finally{$('cancelDictation').disabled=false;}
};
$('voiceOutput').onclick=()=>{
 speakReplies=!speakReplies;
 $('voiceOutput').textContent=speakReplies?'🔊 Voice replies: on':'🔇 Voice replies: off';
};
async function sendChat(){
 const message=$('message').value.trim();if(!message)return;
 bubble(message,'user');$('message').value='';$('sendButton').disabled=true;
 try{const d=await api('/api/chat',{message,history:chatHistory});bubble(d.response,'assistant');if(speakReplies){try{await api('/api/voice/speak',{text:d.response.slice(0,5000)})}catch(voiceError){$('voiceStatus').textContent='Reply generated; speech unavailable: '+voiceError.message}}chatHistory.push({role:'user',content:message},{role:'assistant',content:d.response});while(chatHistory.length>40)chatHistory.shift()}
 catch(e){bubble('Error: '+e.message,'assistant')}finally{$('sendButton').disabled=false}
}
$('sendButton').onclick=sendChat;$('message').addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();sendChat()}});
$('askScreen').onclick=async()=>{
 $('askScreen').disabled=true;
 try{const d=await api('/api/desktop/ask-screen',{question:$('screenQuestion').value||'Describe what is visible on my screen.'});bubble('Screen analysis: '+d.response,'assistant')}
 catch(e){bubble('Screen analysis failed: '+e.message,'assistant')}
 finally{$('askScreen').disabled=false}
};
(async()=>{
 try{const d=await api('/api/desktop/status');screenSize=d.screen;status('Desktop agent ready. Screen: '+d.screen.width+' × '+d.screen.height+'. Preview is off.')}
 catch(e){status('Desktop agent unavailable: '+e.message)}
})();
let shutdownRequested=false;
async function closeLazy(){
 if(shutdownRequested)return;
 shutdownRequested=true;stopPreview();
 $('closeLazy').disabled=true;$('closeLazy').textContent='Closing LAZY…';
 try{await api('/api/shutdown',{});$('status').textContent='LAZY has stopped. You can close this browser tab.'}
 catch(e){shutdownRequested=false;$('closeLazy').disabled=false;$('closeLazy').textContent='Close LAZY';status('Could not stop LAZY: '+e.message)}
}
$('closeLazy').onclick=closeLazy;
function notifyServerClosing(){
 stopPreview();
 if(!shutdownRequested){
  shutdownRequested=true;
  try{
   const queued=navigator.sendBeacon('/api/shutdown',new Blob([], {type:'application/octet-stream'}));
   if(!queued)fetch('/api/shutdown',{method:'POST',keepalive:true}).catch(()=>{});
  }catch(e){fetch('/api/shutdown',{method:'POST',keepalive:true}).catch(()=>{});}
 }
}
window.addEventListener('beforeunload',notifyServerClosing);
window.addEventListener('pagehide',notifyServerClosing);
setInterval(updateVoiceStatus,700);updateVoiceStatus();
</script></body></html>"""
