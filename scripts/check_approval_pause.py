"""Check real LangGraph interruption using a small gate-only graph."""

import asyncio
from uuid import uuid4

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from src.approval_nodes import (
    human_approval_gate,
    prepare_approval_node,
    route_after_approval,
)
from src.state import AgentState, initial_state


def build_probe():
    builder = StateGraph(AgentState)

    builder.add_node("prepare_approval_node", prepare_approval_node)
    builder.add_node("human_approval_gate", human_approval_gate)

    def route_preparation(state):
        if state.get("status") == "error":
            return END
        return "human_approval_gate"

    builder.add_edge(START, "prepare_approval_node")

    builder.add_conditional_edges(
        "prepare_approval_node",
        route_preparation,
        {
            END: END,
            "human_approval_gate": "human_approval_gate",
        },
    )

    # This probe ends after collecting the decision.
    # It never connects to or executes a tool.
    builder.add_edge("human_approval_gate", END)

    return builder.compile(checkpointer=InMemorySaver())


async def pause_at_gate(graph):
    config = {
        "configurable": {
            "thread_id": uuid4().hex,
        },
    }

    state = initial_state()
    state["current_tool_call"] = {
        "id": f"call_{uuid4().hex}",
        "name": "execute_wire_transfer",
        "args": {
            "recipient_id": "V-8812",
            "amount_usd": 1500,
        },
    }

    await graph.ainvoke(state, config)
    snapshot = await graph.aget_state(config)

    assert snapshot.next == ("human_approval_gate",)
    assert snapshot.values["status"] == "paused"

    ticket = snapshot.values["pending_approval"]

    return config, ticket["ticket_id"]


async def main() -> None:
    graph = build_probe()

    config, ticket_id = await pause_at_gate(graph)
    print("PASS: Graph pauses at the human approval gate.")

    approved = await graph.ainvoke(
        Command(
            resume={
                "ticket_id": ticket_id,
                "decision": "APPROVED",
            }
        ),
        config,
    )

    assert approved["approval_status"] == "APPROVED"
    assert approved["pending_approval"]["ticket_id"] == ticket_id
    assert route_after_approval(approved) == "tool_executor_node"

    print("PASS: Approval resumes with the original ticket.")

    config, ticket_id = await pause_at_gate(graph)

    rejected = await graph.ainvoke(
        Command(
            resume={
                "ticket_id": ticket_id,
                "decision": "REJECTED",
            }
        ),
        config,
    )

    assert rejected["approval_status"] == "REJECTED"
    assert route_after_approval(rejected) == "abort_recovery"

    print("PASS: Rejection selects recovery instead of another model call.")

    config, ticket_id = await pause_at_gate(graph)

    invalid = await graph.ainvoke(
        Command(
            resume={
                "ticket_id": "stale-ticket",
                "decision": "APPROVED",
            }
        ),
        config,
    )

    assert invalid["status"] == "error"
    assert route_after_approval(invalid) == "error_node"

    print("PASS: Invalid approval selects controlled termination.")
    print("Approval pause checks passed. No tools or OpenAI calls were used.")


if __name__ == "__main__":
    asyncio.run(main())