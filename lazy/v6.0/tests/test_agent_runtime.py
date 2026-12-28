import json
import pytest
import agent_runtime

class FakeResponse:
    def raise_for_status(self): pass
    def json(self):
        return {"message":{"content":json.dumps({"action":{"type":"finish"},"reason":"Task completed."})}}

class FakeClient:
    def __init__(self,*a,**k): pass
    def __enter__(self): return self
    def __exit__(self,*a): pass
    def post(self,*a,**k): return FakeResponse()

def test_planner_accepts_strict_finish_envelope(monkeypatch):
    monkeypatch.setattr(agent_runtime.httpx,"Client",FakeClient)
    controller=agent_runtime.AgentController("http://127.0.0.1:11434","qwen2.5vl:3b")
    result=controller._plan("image")
    assert result["action"]=={"type":"finish"}

def test_planner_rejects_invalid_envelope(monkeypatch):
    class BadResponse(FakeResponse):
        def json(self): return {"message":{"content":'{"action":"shell","reason":"bad","extra":1}'}}
    class BadClient(FakeClient):
        def post(self,*a,**k): return BadResponse()
    monkeypatch.setattr(agent_runtime.httpx,"Client",BadClient)
    controller=agent_runtime.AgentController("http://127.0.0.1:11434","qwen2.5vl:3b")
    with pytest.raises(ValueError): controller._plan("image")

def test_start_rejects_empty_task():
    controller=agent_runtime.AgentController("http://127.0.0.1:11434","qwen2.5vl:3b")
    with pytest.raises(ValueError): controller.start(" ")

def test_start_prevents_concurrent_tasks(monkeypatch):
    controller=agent_runtime.AgentController("http://127.0.0.1:11434","qwen2.5vl:3b")
    class RunningThread:
        def is_alive(self): return True
    controller._thread=RunningThread()
    with pytest.raises(RuntimeError): controller.start("Open Notepad")
