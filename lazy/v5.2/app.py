"""LAZY 5.2 — local-first browser chat interface for Ollama."""
from __future__ import annotations

import os
from typing import Literal

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

load_dotenv()

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2")
MAX_HISTORY = max(1, int(os.getenv("MAX_HISTORY", "20")))

app = FastAPI(title="LAZY 5.2", version="5.2.0")


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=20000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=20000)
    history: list[ChatMessage] = Field(default_factory=list)


@app.get("/health")
async def health() -> dict[str, str]:
    """Simple local health check; does not contact Ollama."""
    return {"status": "ok", "version": app.version}


@app.get("/", response_class=HTMLResponse)
async def home() -> str:
    return HTML_PAGE


@app.post("/api/chat")
async def chat(payload: ChatRequest) -> dict[str, str]:
    messages = [
        {"role": item.role, "content": item.content}
        for item in payload.history[-MAX_HISTORY:]
    ]
    messages.append({"role": "user", "content": payload.message})

    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(
                f"{OLLAMA_URL}/api/chat",
                json={
                    "model": OLLAMA_MODEL,
                    "messages": messages,
                    "stream": False,
                },
            )
            response.raise_for_status()
            data = response.json()
    except httpx.TimeoutException as exc:
        raise HTTPException(
            status_code=504,
            detail="Ollama took too long to respond. Please try again.",
        ) from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Ollama returned HTTP {exc.response.status_code}. "
                   "Check that Ollama is running and the model is installed.",
        ) from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(
            status_code=502,
            detail="Could not reach Ollama. Start Ollama and try again.",
        ) from exc

    answer = data.get("message", {}).get("content")
    if not isinstance(answer, str):
        raise HTTPException(
            status_code=502,
            detail="Ollama returned an unexpected response.",
        )
    return {"response": answer}


HTML_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>LAZY 5.2</title>
<style>
:root{color-scheme:dark;font-family:system-ui,sans-serif;background:#10131a;color:#eef2f8}
*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;padding:20px}
main{width:min(850px,100%);height:min(820px,92vh);display:flex;flex-direction:column;background:#191f2a;border:1px solid #303949;border-radius:18px;overflow:hidden}
header{padding:20px 24px;border-bottom:1px solid #303949}h1{margin:0;font-size:1.4rem}header p{margin:4px 0 0;color:#aab6c7;font-size:.9rem}
#chat{flex:1;overflow:auto;padding:22px;display:flex;flex-direction:column;gap:14px}
.bubble{max-width:85%;padding:12px 15px;border-radius:14px;white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.5}
.user{align-self:flex-end;background:#315f9f}.assistant{align-self:flex-start;background:#252e3c}
form{display:flex;gap:10px;padding:16px;border-top:1px solid #303949}
textarea{flex:1;resize:vertical;min-height:48px;max-height:150px;padding:12px;border-radius:10px;border:1px solid #465267;background:#101722;color:#fff;font:inherit}
button{padding:0 20px;border:0;border-radius:10px;background:#70a7ed;color:#07111f;font-weight:700;cursor:pointer}
button:disabled{opacity:.5;cursor:wait}#status{padding:0 18px 12px;color:#aab6c7;font-size:.85rem}
@media(max-width:560px){body{padding:0}main{height:100vh;border-radius:0}.bubble{max-width:95%}form{padding:10px}button{padding:0 14px}}
</style>
</head>
<body>
<main>
<header><h1>LAZY 5.2</h1><p>Private, local-first chat powered by your Ollama model.</p></header>
<section id="chat" aria-live="polite">
<div class="bubble assistant">Hello! I'm LAZY. Ask me something to get started.</div>
</section>
<div id="status">Connected to the LAZY interface. Ollama is contacted when you send a message.</div>
<form id="form">
<textarea id="message" placeholder="Message LAZY…" aria-label="Message" required></textarea>
<button id="send" type="submit">Send</button>
</form>
</main>
<script>
const form=document.getElementById('form');
const input=document.getElementById('message');
const chat=document.getElementById('chat');
const status=document.getElementById('status');
const send=document.getElementById('send');
const history=[];
function addBubble(text,role){
  const node=document.createElement('div');
  node.className='bubble '+role;
  node.textContent=text;
  chat.appendChild(node);
  chat.scrollTop=chat.scrollHeight;
}
form.addEventListener('submit',async event=>{
  event.preventDefault();
  const message=input.value.trim();
  if(!message||send.disabled)return;
  addBubble(message,'user');
  input.value='';
  send.disabled=true;
  status.textContent='LAZY is thinking…';
  try{
    const response=await fetch('/api/chat',{
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({message,history})
    });
    const data=await response.json();
    if(!response.ok)throw new Error(data.detail||'Request failed.');
    addBubble(data.response,'assistant');
    history.push({role:'user',content:message},{role:'assistant',content:data.response});
    while(history.length>40)history.shift();
    status.textContent='Ready.';
  }catch(error){
    addBubble('Error: '+error.message,'assistant');
    status.textContent='Could not complete that request.';
  }finally{
    send.disabled=false;
    input.focus();
  }
});
input.addEventListener('keydown',event=>{
  if(event.key==='Enter'&&!event.shiftKey){
    event.preventDefault();
    form.requestSubmit();
  }
});
</script>
</body>
</html>"""
