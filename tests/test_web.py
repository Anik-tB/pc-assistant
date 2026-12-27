import stat
import time

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from backend.main import create_app

TOKEN = "a-test-token-1234567890"


@pytest.fixture
def web(make, config):
    config["web"]["token"] = TOKEN
    config["alerts"]["enabled"] = False
    assistant = make()
    with TestClient(create_app(config, assistant), base_url="http://localhost:8000") as client:
        client.assistant = assistant
        yield client


@pytest.fixture
def signed_in(web):
    assert web.post("/api/login", json={"token": TOKEN}).status_code == 200
    return web


def test_everything_needs_the_login(web):
    paths = [(m, r.path) for r in web.app.routes for m in getattr(r, "methods", None) or [] if r.path.startswith("/api/")]
    assert len(paths) >= 18
    for method, path in paths:
        if path in ("/api/health", "/api/login"):
            continue
        assert web.request(method, path.replace("{pid}", "5001").replace("{task_id}", "1").replace("{name}", "x")).status_code == 401, path
    assert not any(p.ended for p in web.assistant.processes.running)
    with pytest.raises(WebSocketDisconnect):
        with web.websocket_connect("ws://localhost:8000/ws") as socket:
            socket.receive_json()


def test_login(web):
    for _ in range(9):
        assert web.post("/api/login", json={"token": "wrong"}).status_code == 401
    answer = web.post("/api/login", json={"token": TOKEN})
    cookie = answer.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=strict" in cookie and TOKEN not in cookie
    assert web.get("/api/overview").json()["system"] == "linux"
    web.post("/api/login", json={"token": "wrong"})
    assert web.post("/api/login", json={"token": TOKEN}).status_code == 429


def test_token_in_the_header_for_scripts(web):
    assert web.get("/api/overview", headers={"Authorization": f"Bearer {TOKEN}"}).status_code == 200
    assert web.get("/api/overview", headers={"Authorization": "Bearer x"}).status_code == 401


def test_other_pages_cannot_use_the_login(signed_in):
    for origin in ("https://evil.example", "http://localhost:3999", "null"):
        assert signed_in.post("/api/command", json={"input": "status"}, headers={"Origin": origin}).status_code == 403
        with pytest.raises(WebSocketDisconnect):
            with signed_in.websocket_connect("ws://localhost:8000/ws", headers={"Origin": origin}) as socket:
                socket.receive_json()
    assert signed_in.get("/api/overview", headers={"Host": "evil.example"}).status_code == 400
    assert signed_in.post("/api/command", json={"input": "status"}, headers={"Origin": "http://localhost:8000"}).status_code == 200


def test_question_and_answer(signed_in):
    asked = signed_in.post("/api/command", json={"input": "shutdown in 5 minutes"}).json()
    assert asked["state"] == "question" and "5 minutes" in asked["question"]
    assert signed_in.assistant.system.done == []
    done = signed_in.post("/api/command/answer", json={"id": asked["id"], "agree": True}).json()
    assert done["success"] and signed_in.assistant.system.done == [["shutdown", "-h", "+5"]]
    again = signed_in.post("/api/command/answer", json={"id": asked["id"], "agree": True}).json()
    assert not again["success"] and len(signed_in.assistant.system.done) == 1


def test_live_values(signed_in):
    with signed_in.websocket_connect("ws://localhost:8000/ws") as socket:
        message = socket.receive_json()
        assert message["type"] == "stats" and 0 <= message["data"]["ram_percent"] <= 100


def test_routines_tasks_and_history(signed_in):
    assert signed_in.put("/api/routines", json={"name": "Work", "steps": ["status"]}).status_code == 200
    assert signed_in.post("/api/command", json={"input": "run routine work"}).json()["success"]
    assert signed_in.delete("/api/routines/Work").json() == {"ok": True}
    assert signed_in.post("/api/tasks", json={"name": "a", "command": "status", "kind": "interval", "value": "1"}).status_code == 400
    task = signed_in.post("/api/tasks", json={"name": "a", "command": "status", "kind": "once", "value": str(time.time() + 99)}).json()
    assert signed_in.patch(f"/api/tasks/{task['id']}", json={"enabled": False}).status_code == 200
    assert signed_in.delete(f"/api/tasks/{task['id']}").status_code == 200
    assert signed_in.get("/api/history").json()[0]["command"] == "run routine work"
    signed_in.delete("/api/history")
    assert signed_in.get("/api/history").json() == []


def test_processes_and_files(signed_in, home):
    assert signed_in.post("/api/processes/5001/end").status_code == 200
    assert signed_in.post("/api/processes/900/end").status_code == 400
    assert signed_in.get("/api/processes?sort=cpu").json()
    (home / "a.pdf").touch()
    assert len(signed_in.post("/api/files/search", json={"extension": "pdf"}).json()["files"]) == 1
    assert signed_in.post("/api/files/search", json={"extension": "pdf", "path": "/etc"}).status_code == 400


def test_own_token_is_created_and_private(make, config, tmp_path):
    from backend.security import load_token
    folder = tmp_path / "data"
    folder.mkdir(exist_ok=True)
    token = load_token(config, folder)
    assert len(token) > 30 and load_token(config, folder) == token
    assert stat.S_IMODE((folder / "web-token.txt").stat().st_mode) == 0o600
    config["web"]["token"] = "short"
    with pytest.raises(ValueError):
        load_token(config, folder)
