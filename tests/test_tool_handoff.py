"""Regress the live screenshots: prose approval must become a real gate."""

import json
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver

from src.agent_node import asks_for_chat_approval
from src.app import create_app
from src.graph import build_graph
from src.model import create_model
from tests.test_graph_flow import fresh


SCALE_PROSE = (
    "Scaling the auth-service requires human approval. I will propose the "
    "appropriate tool call for this action. Please provide the necessary "
    "approval to proceed with this action."
)
TRANSFER_PROSE = (
    "Transferring funds requires human approval as well. I will propose the "
    "appropriate tool call for this action. Execute a wire transfer of $1,500 "
    "to Vendor ID V-8812. Please provide the necessary approval to proceed."
)


class ProseFirstModel:
    def __init__(self, tool_name):
        self.tool_name = tool_name
        self.calls = 0
        self.required_choices = []

    def bind(self, **kwargs):
        assert kwargs == {"tool_choice": "required"}
        parent = self

        class Bound:
            async def ainvoke(self, messages):
                return await parent.respond(messages, required=True)

        return Bound()

    async def ainvoke(self, messages):
        return await self.respond(messages, required=False)

    async def respond(self, messages, required):
        self.calls += 1
        self.required_choices.append(required)
        if self.calls == 1:
            return AIMessage(content=SCALE_PROSE if self.tool_name == "scale_kubernetes_cluster" else TRANSFER_PROSE)
        if self.calls == 2:
            assert required, "The live retry must request a tool call."
            assert "previous response" in messages[-1].content.lower()
            args = {"service_name": "auth-service", "replica_count": 10} if self.tool_name == "scale_kubernetes_cluster" else {"recipient_id": "V-8812", "amount_usd": 1500}
            return AIMessage(content="", tool_calls=[{"id": "call_repaired", "name": self.tool_name, "args": args, "type": "tool_call"}])
        return AIMessage(content="The approved action was simulated. No real change occurred.")


@pytest.mark.parametrize("tool_name,prompt", [
    ("scale_kubernetes_cluster", "Scale auth-service to 10 replicas."),
    ("execute_wire_transfer", "Transfer $1,500 to V-8812."),
])
@pytest.mark.parametrize("decision", ["APPROVED", "REJECTED"])
def test_prose_first_live_pattern_reaches_real_http_approval_card(tmp_path, tool_name, prompt, decision):
    model = ProseFirstModel(tool_name)
    app = create_app(model=model, database_path=tmp_path / "checkpoint.db")
    with TestClient(app, base_url="https://testserver") as client:
        client.post("/api/login", json={"access_code": "classroom-test-access-code"})
        response = client.post("/api/run", json={"prompt": prompt})
        assert response.status_code == 200
        paused = response.json()
        assert paused["next_nodes"] == ["human_approval_gate"]
        assert paused["state"]["status"] == "paused"
        assert paused["state"]["iteration_count"] == 2
        assert paused["state"]["executed_tool_hashes"] == []
        ticket = paused["state"]["pending_approval"]
        assert ticket["tool_name"] == tool_name
        assert client.get("/api/state").json()["state"]["pending_approval"] == ticket
        result = client.post("/api/approval", json={"ticket_id": ticket["ticket_id"], "decision": decision}).json()["state"]
        assert result["status"] == ("completed" if decision == "APPROVED" else "aborted")
        assert len(result["executed_tool_hashes"]) == (1 if decision == "APPROVED" else 0)
        assert model.required_choices == ([False, True, False] if decision == "APPROVED" else [False, True])


class AlwaysProseModel(ProseFirstModel):
    async def respond(self, messages, required):
        self.calls += 1
        self.required_choices.append(required)
        return AIMessage(content=SCALE_PROSE)


async def test_prose_repair_is_bounded_and_never_fakes_completion():
    model = AlwaysProseModel("scale_kubernetes_cluster")
    graph = build_graph(model, InMemorySaver())
    result = await graph.ainvoke(fresh("Scale auth-service to 10 replicas."), {"configurable": {"thread_id": uuid4().hex}})
    assert result["status"] == "error"
    assert result["error_reason"].startswith("MISSING_TOOL_PROPOSAL")
    assert model.calls == 2
    assert result["iteration_count"] == 2
    assert result["executed_tool_hashes"] == []


async def test_repair_does_not_reset_or_exceed_six_turn_budget():
    model = AlwaysProseModel("scale_kubernetes_cluster")
    state = fresh("Scale auth-service to 10 replicas.")
    state["iteration_count"] = 5
    result = await build_graph(model, InMemorySaver()).ainvoke(state, {"configurable": {"thread_id": uuid4().hex}})
    assert result["status"] == "error"
    assert result["error_reason"].startswith("MAX_ITERATIONS")
    assert result["iteration_count"] == 6
    assert model.calls == 1


@pytest.mark.parametrize("text", [
    "Sensitive tools require human approval; read-only tools do not.",
    "Your name is John.",
    "The approved scaling simulation completed.",
])
def test_information_and_final_answers_do_not_trigger_repair(text):
    assert not asks_for_chat_approval(AIMessage(content=text))


async def test_required_retry_preserves_tool_schemas_in_actual_sdk_payload(monkeypatch):
    requests = []

    def transport(request):
        requests.append(json.loads(request.content))
        return httpx.Response(200, json={
            "id": "chatcmpl-test", "object": "chat.completion", "created": 1,
            "model": "gpt-4o-mini", "choices": [{"index": 0, "finish_reason": "tool_calls", "message": {
                "role": "assistant", "content": None, "tool_calls": [{"id": "call_payload", "type": "function", "function": {
                    "name": "scale_kubernetes_cluster", "arguments": '{"service_name":"auth-service","replica_count":10}'
                }}]
            }}], "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        })

    async with httpx.AsyncClient(transport=httpx.MockTransport(transport)) as client:
        monkeypatch.setattr("src.model.ChatOpenAI", lambda **kwargs: ChatOpenAI(**kwargs, http_async_client=client))
        model = create_model()
        response = await model.bind(tool_choice="required").ainvoke([HumanMessage(content="Scale auth-service to 10 replicas.")])
    assert response.tool_calls[0]["name"] == "scale_kubernetes_cluster"
    assert requests[0]["tool_choice"] == "required"
    assert requests[0]["parallel_tool_calls"] is False
    assert len(requests[0]["tools"]) == 4
