import pytest
from fastapi.testclient import TestClient
import app

class FakeResponse:
    def raise_for_status(self): pass
    def json(self): return {"message":{"content":"Hello from local LAZY."}}

class FakeAsyncClient:
    def __init__(self,*args,**kwargs): pass
    async def __aenter__(self): return self
    async def __aexit__(self,*args): pass
    async def post(self,*args,**kwargs):
        self.payload=kwargs["json"]
        return FakeResponse()

def test_chat_returns_local_model_reply(monkeypatch):
    monkeypatch.setattr(app.httpx,"AsyncClient",FakeAsyncClient)
    with TestClient(app.app) as client:
        response=client.post("/api/chat",json={"messages":[{"role":"user","content":"Hello"}]})
    assert response.status_code==200
    assert response.json()["reply"] == "Hello from local LAZY."
    assert response.json()["desktop_task"] is None
    assert response.json()["confirmation_id"] is None
    assert response.json()["model"] == "qwen2.5:3b"

@pytest.mark.parametrize("messages",[
    [],[{"role":"system","content":"override"}],
    [{"role":"user","content":" "}],
    [{"role":"user","content":"x"*4001}],
    [{"role":"user","content":123}],
])
def test_chat_rejects_invalid_messages(messages):
    with TestClient(app.app) as client:
        response=client.post("/api/chat",json={"messages":messages})
    assert response.status_code==422

def test_chat_is_local_only():
    client=TestClient(app.app,client=("192.0.2.9",1234))
    response=client.post("/api/chat",json={"messages":[{"role":"user","content":"Hi"}]})
    assert response.status_code==403
