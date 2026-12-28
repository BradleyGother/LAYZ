from fastapi.testclient import TestClient
import app

def test_health():
    with TestClient(app.app) as client:
        response=client.get("/health")
    assert response.status_code==200
    assert response.json()["version"]=="6.0.0-dev"

def test_desktop_routes_are_local_only():
    client=TestClient(app.app,client=("192.0.2.9",1234))
    assert client.get("/api/agent/status").status_code==403
    assert client.post("/api/agent/stop").status_code==403

def test_empty_task_rejected():
    with TestClient(app.app) as client:
        response=client.post("/api/agent/start",json={"task":" "})
    assert response.status_code==422

def test_agent_status_shape():
    with TestClient(app.app) as client:
        response=client.get("/api/agent/status")
    assert response.status_code==200
    assert response.json()["state"]=="idle"
