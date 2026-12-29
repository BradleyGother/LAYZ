"""LAZY 6.0 local API — conversational chat separated from desktop tasks."""
from __future__ import annotations
import os, asyncio, threading, json
import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from agent_runtime import AgentController
from desktop_agent import capture_screen, screen_size
from voice_engine import VoiceEngine
from update_manager import check_for_updates, stage_update_and_restart
from voice_controls import install_voice_controls

OLLAMA_URL=os.getenv("OLLAMA_URL","http://127.0.0.1:11434").rstrip("/")
VISION_MODEL=os.getenv("VISION_MODEL","qwen2.5vl:3b")
CHAT_MODEL=os.getenv("CHAT_MODEL","qwen2.5:3b")
CHAT_SYSTEM_PROMPT=("You are LAZY, a helpful local conversational assistant. Return only a valid JSON object with exactly two keys: reply (string) and desktop_task (string or null). "
"For the latest user message, set desktop_task to the exact latest user message when it clearly and explicitly asks you to perform an action on this Windows desktop, such as opening an application, navigating a browser, typing text, or interacting with the desktop. Preserve the wording and any quoted text exactly; do not invent extra actions. "
"Set desktop_task to null for questions, explanations, recommendations, brainstorming, ordinary writing requests, or vague/ambiguous mentions that do not explicitly ask for a desktop action. "
"When desktop_task is not null, reply naturally and ask: Would you like me to run that as a desktop task? Never claim the task has already been performed. A desktop task is only started after the user confirms. Conversation itself is never permission to control the desktop.")
app=FastAPI(title="LAZY 6.0 Autonomous Assistant",version="6.0.10")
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
*{box-sizing:border-box}body{font:15px system-ui;background:#10151e;color:#eef;margin:0;padding:22px;max-width:1050px;margin:auto}h1{margin:0 0 4px}small,.muted{color:#aab8c8}.layout{display:grid;grid-template-columns:minmax(0,1.4fr) minmax(280px,.8fr);gap:18px;margin-top:18px}.panel{background:#182230;border:1px solid #39495d;padding:16px;min-width:0}.chatlog{height: min(55vh,520px);min-height:300px;overflow:auto;background:#111a26;border:1px solid #39495d;padding:12px}.message{padding:11px 13px;margin:0 0 10px;white-space:pre-wrap;overflow-wrap:anywhere;border:1px solid #34465b}.user{background:#24364b}.assistant{background:#1b2938}.who{font-size:12px;color:#aab8c8;margin-bottom:4px}button,input,textarea{font:inherit;color:#eef;background:#25364a;border:1px solid #566b82;border-radius:0;padding:10px}button{cursor:pointer}button:hover{background:#344a63}input,textarea{width:100%;background:#111a26}textarea{resize:vertical;min-height:72px}.chatentry{display:flex;gap:8px;margin-top:10px}.chatentry textarea{flex:1}.chatentry button{min-width:84px}.taskinput{margin:10px 0}.taskbuttons{display:flex;gap:8px;flex-wrap:wrap}.status{padding:10px;background:#111a26;margin:10px 0}.chat-actions{margin-top:7px}.chat-actions button{font-size:12px;padding:5px 8px}.screen{width:100%;margin-top:10px;border:1px solid #53657b}.screen-placeholder{display:flex;align-items:center;gap:9px;width:100%;min-height:58px;margin-top:10px;padding:12px;border:1px solid #53657b;background:#111a26;color:#aab8c8}.info-icon{display:inline-flex;align-items:center;justify-content:center;flex:0 0 20px;width:20px;height:20px;border:1px solid #91a7bf;border-radius:50%;font-size:13px;font-weight:700;font-style:normal;color:#d6e3f1}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#111a26;padding:10px;font-size:12px}@media(max-width:760px){.layout{grid-template-columns:1fr}.chatlog{height:45vh}}
</style></head><body><h1>LAZY 6.0 <small>Development</small></h1><div class="muted">Talk naturally first. Desktop actions only happen when you explicitly start a task.</div><div class="taskbuttons" style="margin-top:12px"><button id="checkUpdates">Check for updates</button><button id="installUpdate" disabled>Install update &amp; restart</button><span id="updateStatus" class="muted">Updates are checked manually.</span></div><div class="layout">
<section class="panel"><h2>Conversation</h2><div id="chatlog" class="chatlog" aria-live="polite"><div class="message assistant"><div class="who">LAZY</div>Hello! I'm ready to chat. You can type or use the microphone. Nothing in this conversation will operate your desktop unless you add it as a task and start it.</div></div>
<div class="chatentry"><textarea id="chatInput" rows="2" placeholder="Message LAZY… (Enter to send, Shift+Enter for a new line)"></textarea><button onclick="sendChat()">Send</button></div>
<div class="taskbuttons" style="margin-top:8px"><button onclick="listen()">Start microphone</button><button onclick="finishDictation()">Finish speaking</button><button onclick="cancelDictation()">Cancel recording</button><button id="speech" onclick="toggleSpeech()">Voice replies: on</button></div><div id="voice" class="muted" style="margin-top:8px">Offline microphone ready. Dictation goes into the conversation.</div></section>
<section class="panel"><h2>Desktop task</h2><p class="muted">Only put instructions here when you want LAZY to operate the desktop.</p><textarea id="task" class="taskinput" rows="4" placeholder="A task you explicitly want LAZY to perform…"></textarea><div class="taskbuttons"><button onclick="start()">Start task</button><button onclick="stop()">STOP</button></div><div id="status" class="status">Desktop control is idle.</div><button onclick="refresh()">Refresh screen preview</button><div id="screenPlaceholder" class="screen-placeholder" role="status"><span class="info-icon" aria-hidden="true">i</span><span>Desktop preview appears when refreshed.</span></div><img id="screen" class="screen" alt="Desktop screen preview" hidden><details style="margin-top:12px"><summary>Task diagnostics</summary><pre id="log"></pre></details></section>
</div><script>
async function api(p,b){let r=await fetch(p,{method:b?'POST':'GET',headers:{'Content-Type':'application/json'},body:b?JSON.stringify(b):undefined});let d=await r.json();if(!r.ok)throw Error(d.detail||'Request failed');return d}
let voiceReplies=true,chatHistory=[],lastTranscript='',pendingDesktopTask=null;
let availableUpdate=false;
async function checkUpdates(){const check=document.getElementById('checkUpdates'),install=document.getElementById('installUpdate'),status=document.getElementById('updateStatus');check.disabled=true;install.disabled=true;status.textContent='Checking GitHub for updates…';try{const d=await api('/api/update/check');availableUpdate=!!d.update_available;install.disabled=!availableUpdate;status.textContent=availableUpdate?('Update '+d.latest_version+' is available. '+(d.notes||'')):'LAZY is up to date ('+d.current_version+').'}catch(e){status.textContent='Update check failed: '+e.message}finally{check.disabled=false}}
async function installUpdate(){if(!availableUpdate)return;const check=document.getElementById('checkUpdates'),install=document.getElementById('installUpdate'),status=document.getElementById('updateStatus');check.disabled=true;install.disabled=true;status.textContent='Downloading and verifying update… LAZY will restart automatically.';try{const d=await api('/api/update/install',{});status.textContent=d.message||'LAZY is restarting to install the update.'}catch(e){status.textContent='Update failed: '+e.message;check.disabled=false;install.disabled=false}}
document.getElementById('checkUpdates').addEventListener('click',checkUpdates);
document.getElementById('installUpdate').addEventListener('click',installUpdate);
function addMessage(role,content,taskText=null){let box=document.createElement('div');box.className='message '+role;let who=document.createElement('div');who.className='who';who.textContent=role==='user'?'You':'LAZY';let body=document.createElement('div');body.textContent=content;box.append(who,body);if(role==='user'){let actions=document.createElement('div');actions.className='chat-actions';let b=document.createElement('button');b.textContent='Add this message to task';b.onclick=()=>{document.getElementById('task').value=content;document.getElementById('task').focus();document.getElementById('status').textContent='Message copied to task. Review it, then press Start task when ready.'};actions.append(b);box.append(actions)}if(role==='assistant'&&taskText){pendingDesktopTask=taskText;let actions=document.createElement('div');actions.className='chat-actions';let yes=document.createElement('button');yes.textContent='Yes, run desktop task';yes.onclick=()=>confirmDesktopTask(true);let no=document.createElement('button');no.textContent='No, just chat';no.onclick=()=>confirmDesktopTask(false);actions.append(yes,no);box.append(actions)}document.getElementById('chatlog').append(box);document.getElementById('chatlog').scrollTop=999999}
async function confirmDesktopTask(approved){let task=pendingDesktopTask;pendingDesktopTask=null;if(!task)return;if(!approved){addMessage('assistant','Okay. I will leave the desktop alone.');return}document.getElementById('task').value=task;document.getElementById('status').textContent='Confirmed. Starting the desktop task…';await start()}
function isYes(text){return /^(yes|yeah|yep|sure|do it|run it|go ahead|please do|okay|ok)[.!\\s]*$/i.test(text.trim())}
function isNo(text){return /^(no|no thanks|not now|cancel|leave it|just chat)[.!\\s]*$/i.test(text.trim())}
async function sendChat(text){let input=document.getElementById('chatInput');let message=(text??input.value).trim();if(!message)return;input.value='';if(pendingDesktopTask&&isYes(message)){addMessage('user',message);await confirmDesktopTask(true);return 'confirmed'}if(pendingDesktopTask&&isNo(message)){addMessage('user',message);await confirmDesktopTask(false);return 'declined'}if(pendingDesktopTask)pendingDesktopTask=null;chatHistory.push({role:'user',content:message});addMessage('user',message);input.disabled=true;try{let d=await api('/api/chat',{messages:chatHistory});chatHistory.push({role:'assistant',content:d.reply});addMessage('assistant',d.reply,d.desktop_task||null);if(voiceReplies){try{await api('/api/voice/speak',{text:d.reply.slice(0,5000)})}catch(e){document.getElementById('voice').textContent=e.message}}return d.desktop_task?'confirmation-pending':'sent'}catch(e){chatHistory.pop();addMessage('assistant','I could not reach the local chat model: '+e.message);return 'error'}finally{input.disabled=false;input.focus()}}
document.getElementById('chatInput').addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();sendChat()}});
function toggleSpeech(){voiceReplies=!voiceReplies;document.getElementById('speech').textContent=voiceReplies?'Voice replies: on':'Voice replies: off'}
async function listen(){try{await api('/api/voice/start',{});document.getElementById('voice').textContent='Listening locally. Speak naturally, then select Finish speaking.'}catch(e){document.getElementById('voice').textContent=e.message}}
async function finishDictation(){try{let d=await api('/api/voice/stop',{});let transcript=(d.transcript||'').trim();if(d.agent){document.getElementById('voice').textContent='Stop command received.';document.getElementById('status').textContent='Stop requested.'}else if(transcript){document.getElementById('voice').textContent='Recognised. Sending to conversation…';let outcome=await sendChat(transcript);document.getElementById('voice').textContent=outcome==='confirmation-pending'?'Request sent. Say “yes” to run it as a desktop task, or choose No in the conversation.':outcome==='confirmed'?'Confirmation received. Desktop task started.':outcome==='declined'?'Okay, desktop task cancelled.':'Voice message sent to conversation.'}else{document.getElementById('voice').textContent=d.message||'No speech detected.'}}catch(e){document.getElementById('voice').textContent=e.message}}
async function cancelDictation(){try{await api('/api/voice/cancel',{});document.getElementById('voice').textContent='Dictation cancelled.'}catch(e){document.getElementById('voice').textContent=e.message}}
async function start(){try{let task=document.getElementById('task').value.trim();if(!task)throw Error('Add an instruction to the task box first.');let d=await api('/api/agent/start',{task});document.getElementById('status').textContent='Task started';poll()}catch(e){document.getElementById('status').textContent=e.message}}
async function stop(){try{await api('/api/agent/stop',{});document.getElementById('status').textContent='Stop requested'}catch(e){document.getElementById('status').textContent=e.message}}
async function refresh(){try{let d=await api('/api/desktop/screen');let screen=document.getElementById('screen');screen.src='data:image/jpeg;base64,'+d.image;screen.hidden=false;document.getElementById('screenPlaceholder').hidden=true}catch(e){document.getElementById('status').textContent=e.message}}
async function poll(){try{let d=await api('/api/agent/status');document.getElementById('status').textContent=d.state+' — '+d.message;document.getElementById('log').textContent=JSON.stringify(d,null,2);if(d.state==='running'||d.state==='stopping'){await refresh();setTimeout(poll,900)}else await refresh()}catch(e){document.getElementById('status').textContent=e.message}}
document.addEventListener('keydown',e=>{if(e.key==='Escape')stop()});
</script></body></html>"""
    return html.replace("LAZY 6.0", f"LAZY {app.version}")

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
        return {"reply":reply.strip(),"desktop_task":task.strip() if task else None,"model":CHAT_MODEL}
    except (httpx.HTTPError,ValueError) as exc:
        raise HTTPException(503,detail=f"Local chat model unavailable: {exc}") from exc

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
