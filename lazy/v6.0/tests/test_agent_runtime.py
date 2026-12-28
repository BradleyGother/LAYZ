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


def test_click_coordinates_scale_to_native_display():
    action = agent_runtime.scale_click_action(
        {"type": "click", "x": 500, "y": 300},
        {"width": 2880, "height": 1800},
    )
    assert (action["x"], action["y"]) == (1000, 600)

def test_click_coordinates_keep_native_scale_on_standard_display():
    action = agent_runtime.scale_click_action(
        {"type": "click", "x": 500, "y": 300},
        {"width": 1280, "height": 720},
    )
    assert (action["x"], action["y"]) == (500, 300)

def test_non_click_action_is_not_scaled():
    action = {"type": "type", "text": "hello"}
    assert agent_runtime.scale_click_action(action, {"width": 2880, "height": 1800}) is action
