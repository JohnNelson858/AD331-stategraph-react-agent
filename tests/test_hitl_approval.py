"""Durable suspension, exact authorization, rejection, and queued actions."""

from copy import deepcopy
from uuid import uuid4

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from scripts.check_graph_controls import check_persistent_approval, check_rejection
from src.approval import create_approval_ticket, validate_approval_decision
from src.demo_model import RehearsalModel
from src.graph import build_graph
from src.tool_executor import tool_executor_node
from tests.test_graph_flow import fresh


async def test_sqlite_interruption_and_approval_after_reopening():
    await check_persistent_approval()


async def test_rejection_aborts_without_reprompting():
    await check_rejection()


def test_approval_rejects_changed_arguments_and_stale_tickets():
    request = {"id": "call_one", "name": "execute_wire_transfer", "args": {"recipient_id": "V-8812", "amount_usd": 1500}}
    ticket = create_approval_ticket(request)
    changed = deepcopy(request)
    changed["args"]["amount_usd"] = 9000
    with pytest.raises(ValueError, match="arguments changed"):
        validate_approval_decision(ticket, changed, {"ticket_id": ticket["ticket_id"], "decision": "APPROVED"})
    with pytest.raises(ValueError, match="stale"):
        validate_approval_decision(ticket, request, {"ticket_id": "old", "decision": "APPROVED"})


async def test_executor_independently_blocks_unapproved_action():
    state = fresh("Transfer.")
    state["current_tool_call"] = {"id": "call_one", "name": "execute_wire_transfer", "args": {"recipient_id": "V-8812", "amount_usd": 1500}}
    update = await tool_executor_node(state)
    assert update["status"] == "error"
    assert not update.get("messages")
    assert state["executed_tool_hashes"] == []


async def test_combined_workflow_requires_two_separate_tickets():
    graph = build_graph(RehearsalModel(), InMemorySaver())
    config = {"configurable": {"thread_id": uuid4().hex}}
    first = await graph.ainvoke(fresh("Check auth-service error rate. If over 5%, scale replicas to 10 and transfer $1,500 to V-8812."), config)
    ticket_one = first["pending_approval"]
    assert ticket_one["tool_name"] == "scale_kubernetes_cluster"
    assert len(first["executed_tool_hashes"]) == 1
    second = await graph.ainvoke(Command(resume={"ticket_id": ticket_one["ticket_id"], "decision": "APPROVED"}), config)
    ticket_two = second["pending_approval"]
    assert ticket_two["tool_name"] == "execute_wire_transfer"
    assert ticket_two["ticket_id"] != ticket_one["ticket_id"]
    final = await graph.ainvoke(Command(resume={"ticket_id": ticket_two["ticket_id"], "decision": "REJECTED"}), config)
    assert final["status"] == "aborted"
    assert len(final["executed_tool_hashes"]) == 2  # Metrics + approved scale; no transfer.
