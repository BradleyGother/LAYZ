"""LAZY 6.0 local API — isolated from LAZY 5.4."""
from __future__ import annotations
import os, asyncio
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from agent_runtime import AgentController
from desktop_agent import capture_screen, screen_size
from voice_engine import VoiceEngine

OLLAMA_URL=os.getenv("OLLAMA_URL","http://127.0.0.1:11434").rstrip("/")
VISION_MODEL=os.getenv("VISION_MODEL","qwen2.5vl:3b")
app=FastAPI(title="LAZY 6.0 Autonomous Assistant",version="6.0.0-dev")
agent=AgentController(OLLAMA_URL,VISION_MODEL)
voice=VoiceEngine(on_stop=agent.stop)

def require_local(request: Request):
    host=request.client.host if request.client else ""
    if host not in {"127.0.0.1","::1","localhost","testclient"}:
        raise HTTPException(status_code=403,detail="LAZY desktop control is local-PC only.")

@app.get("/health")
async def health(): return {"status":"ok","version":app.version}

@app.get("/",response_class=HTMLResponse)
async def home():
    return """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>LAZY 6.0</title><style>body{font:16px system-ui;background:#10151e;color:#eef;padding:24px;max-width:900px;margin:auto}button,input{font:inherit;padding:12px;background:#27364a;color:white;border:1px solid #53657b}input{width:min(70%,600px)}img{max-width:100%;border:1px solid #53657b}pre{white-space:pre-wrap;background:#202a38;padding:12px}</style><h1>LAZY 6.0 <small>Development</small></h1><p>Local desktop-control prototype. Press Start only when you are ready for LAZY to operate the visible desktop.</p><p><input id="task" placeholder="Tell LAZY what to do, e.g. open Notepad"><button onclick="start()">Start task</button> <button onclick="stop()">STOP</button></p><p><button onclick="listen()">Dictate task</button> <button onclick="finishDictation()">Finish dictation</button> <button onclick="cancelDictation()">Cancel dictation</button></p><p id="voice">Offline voice is ready. Dictation is push-to-talk.</p><p><button onclick="toggleSpeech()" id="speech">Voice replies: on</button></p><p id="status">Desktop control is idle.</p><img id="screen" alt="Live desktop preview disabled"><p><button onclick="refresh()">Refresh screen preview</button></p><pre id="log"></pre><script>async function api(p,b){let r=await fetch(p,{method:b?'POST':'GET',headers:{'Content-Type':'application/json'},body:b?JSON.stringify(b):undefined});let d=await r.json();if(!r.ok)throw Error(d.detail||'Request failed');return d}let voiceReplies=true,spokenTask=false;function toggleSpeech(){voiceReplies=!voiceReplies;document.getElementById("speech").textContent=voiceReplies?"Voice replies: on":"Voice replies: off"}async function listen(){try{await api("/api/voice/start",{});document.getElementById("voice").textContent="Listening locally. Say your task, then select Finish dictation."}catch(e){document.getElementById("voice").textContent=e.message}}async function finishDictation(){try{let d=await api("/api/voice/stop",{});if(d.agent){document.getElementById("voice").textContent="Stop command received.";document.getElementById("status").textContent="Stop requested."}else if(d.transcript){document.getElementById("task").value=d.transcript;document.getElementById("voice").textContent="Recognised: "+d.transcript+" — starting task.";await start()}else{document.getElementById("voice").textContent=d.message||"No speech detected."}}catch(e){document.getElementById("voice").textContent=e.message}}async function cancelDictation(){try{await api("/api/voice/cancel",{});document.getElementById("voice").textContent="Dictation cancelled."}catch(e){document.getElementById("voice").textContent=e.message}}async function start(){try{spokenTask=false;let d=await api('/api/agent/start',{task:document.getElementById('task').value});document.getElementById('status').textContent='Task started';poll()}catch(e){document.getElementById('status').textContent=e.message}}async function stop(){try{await api('/api/agent/stop',{});document.getElementById('status').textContent='Stop requested'}catch(e){document.getElementById('status').textContent=e.message}}async function refresh(){try{let d=await api('/api/desktop/screen');document.getElementById('screen').src='data:image/jpeg;base64,'+d.image}catch(e){document.getElementById('status').textContent=e.message}}async function poll(){let d=await api('/api/agent/status');document.getElementById('status').textContent=d.state+' — '+d.message;document.getElementById('log').textContent=JSON.stringify(d,null,2);if(d.state==='running'||d.state==='stopping'){await refresh();setTimeout(poll,900)}else{if(voiceReplies&&!spokenTask&&d.message){spokenTask=true;try{await api('/api/voice/speak',{text:'LAZY '+d.state+'. '+d.message})}catch(e){}}await refresh()}}document.addEventListener('keydown',e=>{if(e.key==='Escape')stop()});</script></html>"""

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

@app.post("/api/agent/start")
async def agent_start(request: Request,payload: dict):
    require_local(request)
    task=payload.get("task")
    if not isinstance(task,str):raise HTTPException(422,detail="Task must be text.")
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

@app.post("/api/voice/cancel")
async def voice_cancel(request: Request):
    require_local(request)
    return voice.stop(cancel=True)

@app.on_event("shutdown")
def stop_agent():
    agent.stop()
    voice.shutdown()
