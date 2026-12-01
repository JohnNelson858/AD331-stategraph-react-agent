"""Autonomous traversal, memory, and returned-state correctness."""

from copy import deepcopy
from uuid import uuid4

from langchain_core.messages import HumanMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver

from src.agent_node import make_agent_node
from src.demo_model import RehearsalModel
from src.graph import build_graph
from src.state import initial_state


def fresh(prompt):
    state = initial_state()
    state["messages"] = [HumanMessage(content=prompt)]
    return state


async def test_safe_autonomous_traversal():
    graph = build_graph(RehearsalModel(), InMemorySaver())
    result = await graph.ainvoke(fresh("Check auth-service metrics."), {"configurable": {"thread_id": uuid4().hex}})
    assert result["status"] == "completed"
    assert [e["node"] for e in result["trace"]] == ["agent_node", "select_tool_node", "circuit_breaker_node", "tool_executor_node", "agent_node"]
    assert result["iteration_count"] == 2
    assert len([m for m in result["messages"] if isinstance(m, ToolMessage)]) == 1


async def test_multi_turn_memory_and_thread_isolation():
    graph = build_graph(RehearsalModel(), InMemorySaver())
    config = {"configurable": {"thread_id": uuid4().hex}}
    await graph.ainvoke(fresh("My name is John."), config)
    recalled = await graph.ainvoke(fresh("What is my name?"), config)
    assert "John" in recalled["messages"][-1].content
    unrelated = await graph.ainvoke(fresh("What is my name?"), {"configurable": {"thread_id": uuid4().hex}})
    assert unrelated["messages"][-1].content == "I do not have your name in this conversation."


async def test_reasoning_returns_updates_without_mutating_state():
    state = fresh("Check auth-service metrics.")
    before = deepcopy(state)
    update = await make_agent_node(RehearsalModel())(state)
    assert state == before
    assert update["iteration_count"] == 1
    assert update["pending_tool_calls"][0]["name"] == "query_service_metrics"
