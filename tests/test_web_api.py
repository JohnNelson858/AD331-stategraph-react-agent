"""Authenticated API, isolation, approvals, and diagnostics through HTTP."""

import pytest
from fastapi.testclient import TestClient

from src.app import create_app
from src.demo_model import RehearsalModel


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(model=RehearsalModel(), database_path=tmp_path / "checkpoints.db"), base_url="https://testserver") as connection:
        yield connection


def login(client):
    result = client.post("/api/login", json={"access_code": "classroom-test-access-code"})
    assert result.status_code == 200
    return result


def test_dashboard_and_static_assets_exist_in_fresh_checkout(client):
    assert client.get("/").status_code == 200
    assert "Reason. Pause. Resume." in client.get("/").text
    for path in ("/static/app.js", "/static/style.css"):
        assert client.get(path).status_code == 200


def test_health_authentication_and_cookie_flags(client):
    assert client.get("/api/health").json()["max_iterations"] == 6
    assert client.get("/api/state").status_code == 401
    assert client.post("/api/run", json={"prompt": "Check metrics"}).status_code == 401
    assert client.post("/api/login", json={"access_code": "wrong"}).status_code == 401
    response = login(client)
    assert "httponly" in response.headers["set-cookie"].lower()
    assert "samesite=strict" in response.headers["set-cookie"].lower()


def test_independent_browser_sessions(client):
    one = login(client).json()["thread_id"]
    cookies = dict(client.cookies)
    assert client.post("/api/run", json={"prompt": "My name is John."}).status_code == 200
    client.cookies.clear()
    two = login(client).json()["thread_id"]
    assert one != two
    assert client.get("/api/state").json()["state"]["messages"] == []
    client.cookies.clear()
    client.cookies.update(cookies)
    result = client.post("/api/run", json={"prompt": "What is my name?"}).json()
    assert "John" in result["state"]["messages"][-1]["content"]


def test_approval_refresh_stale_and_double_submission(client):
    login(client)
    paused = client.post("/api/run", json={"prompt": "Transfer $1,500 to V-8812."}).json()
    ticket = paused["state"]["pending_approval"]["ticket_id"]
    refreshed = client.get("/api/state").json()
    assert refreshed["state"]["pending_approval"]["ticket_id"] == ticket
    assert client.post("/api/run", json={"prompt": "another request"}).status_code == 409
    assert client.post("/api/approval", json={"ticket_id": "stale", "decision": "APPROVED"}).status_code == 400
    assert client.get("/api/state").json()["state"]["pending_approval"]["ticket_id"] == ticket
    completed = client.post("/api/approval", json={"ticket_id": ticket, "decision": "APPROVED"})
    assert completed.json()["state"]["status"] == "completed"
    assert client.post("/api/approval", json={"ticket_id": ticket, "decision": "APPROVED"}).status_code == 409


def test_rejection_and_new_conversation(client):
    login(client)
    initial = client.post("/api/run", json={"prompt": "Scale auth-service to 10 replicas."}).json()
    ticket = initial["state"]["pending_approval"]["ticket_id"]
    rejected = client.post("/api/approval", json={"ticket_id": ticket, "decision": "REJECTED"}).json()
    assert rejected["state"]["status"] == "aborted"
    assert not any(e["node"] == "tool_executor_node" and e.get("tool_name") == "scale_kubernetes_cluster" for e in rejected["state"]["trace"])
    old = rejected["thread_id"]
    assert client.post("/api/conversations/new", json={}).json()["thread_id"] != old
    assert client.get("/api/state").json()["state"]["messages"] == []


def test_deterministic_failure_toggle_uses_real_breaker(client):
    login(client)
    result = client.post("/api/run", json={"prompt": "Exercise repeat detector", "fault_injection": True})
    assert result.status_code == 200
    state = result.json()["state"]
    assert state["error_reason"].startswith("DUPLICATE_TOOL_CALL")
    assert state["iteration_count"] == 2
    assert len(state["executed_tool_hashes"]) == 1


def test_prompt_and_state_override_rejection(client):
    login(client)
    assert client.post("/api/run", json={"prompt": " "}).status_code == 400
    for field, value in (("thread_id", "other"), ("approval_status", "APPROVED"), ("iteration_count", 0)):
        assert client.post("/api/run", json={"prompt": "check", field: value}).status_code == 422


def test_cross_origin_writes_are_rejected(client):
    assert client.post("/api/login", json={"access_code": "classroom-test-access-code"}, headers={"Origin": "https://unrelated.example"}).status_code == 403


def test_tool_and_graph_contracts(client):
    login(client)
    tools = client.get("/api/tools").json()["tools"]
    assert len(tools) == 4
    assert sum(t["is_sensitive"] for t in tools) == 2
    assert "human_approval_gate" in client.get("/api/graph").json()["nodes"]


def test_logout_removes_session_access(client):
    login(client)
    assert client.post("/api/logout", json={}).status_code == 200
    assert client.get("/api/state").status_code == 401
