"""Integration checks for HITL, memory, persistence, and cycle bounds."""

import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from src.checkpoint import open_checkpointer
from src.graph import build_graph
from src.state import initial_state


def configuration():
    return {"configurable": {"thread_id": uuid4().hex}}


def user_input(prompt, fault=False):
    state = initial_state()
    state["run_id"] = uuid4().hex
    state["messages"] = [HumanMessage(content=prompt)]
    state["fault_injection"] = fault
    return state


def proposed_call(name, arguments):
    return AIMessage(
        content="",
        tool_calls=[
            {
                "id": f"call_{uuid4().hex}",
                "name": name,
                "args": arguments,
                "type": "tool_call",
            }
        ],
    )


class TransferModel:
    def __init__(self):
        self.calls = 0

    async def ainvoke(self, messages):
        self.calls += 1

        if isinstance(messages[-1], ToolMessage):
            return AIMessage(
                content="The approved transfer simulation completed."
            )

        return proposed_call(
            "execute_wire_transfer",
            {"recipient_id": "V-8812", "amount_usd": 1500},
        )


class RepeatingModel:
    def __init__(self):
        self.calls = 0

    async def ainvoke(self, messages):
        self.calls += 1

        return proposed_call(
            "query_service_metrics",
            {"service_name": "auth-service"},
        )


class ChangingScaleModel:
    def __init__(self):
        self.calls = 0

    async def ainvoke(self, messages):
        self.calls += 1

        # Different arguments avoid the duplicate-call breaker.
        # The reasoning-turn bound must still stop this workflow.
        return proposed_call(
            "scale_kubernetes_cluster",
            {
                "service_name": "auth-service",
                "replica_count": self.calls,
            },
        )


class MemoryModel:
    async def ainvoke(self, messages):
        name = None

        for message in messages:
            if isinstance(message, HumanMessage):
                content = str(message.content)

                if content.startswith("My name is "):
                    name = content.removeprefix("My name is ").rstrip(".")

        if str(messages[-1].content) == "What is my name?":
            return AIMessage(
                content=(
                    f"Your name is {name}."
                    if name
                    else "I do not have your name."
                )
            )

        return AIMessage(content="I will remember that in this conversation.")


async def check_persistent_approval():
    model = TransferModel()
    config = configuration()

    with TemporaryDirectory() as directory:
        database = Path(directory) / "checkpoints.db"

        async with open_checkpointer(database) as saver:
            graph = build_graph(model, saver)

            await graph.ainvoke(
                user_input("Transfer $1,500 to V-8812."),
                config,
            )

            snapshot = await graph.aget_state(config)

            assert snapshot.next == ("human_approval_gate",)
            assert snapshot.values["status"] == "paused"
            assert snapshot.values["executed_tool_hashes"] == []
            assert model.calls == 1

            ticket_id = snapshot.values["pending_approval"]["ticket_id"]

            print("PASS: Sensitive workflow pauses before tool execution.")

        # Rebuild the graph using a newly opened database connection.
        async with open_checkpointer(database) as saver:
            graph = build_graph(model, saver)
            restored = await graph.aget_state(config)

            assert (
                restored.values["pending_approval"]["ticket_id"]
                == ticket_id
            )

            result = await graph.ainvoke(
                Command(
                    resume={
                        "ticket_id": ticket_id,
                        "decision": "APPROVED",
                    }
                ),
                config,
            )

            assert result["status"] == "completed"
            assert len(result["executed_tool_hashes"]) == 1
            assert result["pending_approval"] is None
            assert model.calls == 2

            executions = [
                entry
                for entry in result["trace"]
                if entry["node"] == "tool_executor_node"
            ]

            assert len(executions) == 1
            assert executions[0]["result"]["simulated"] is True

            print("PASS: SQLite-restored approval completes one simulated action.")


async def check_rejection():
    model = TransferModel()
    graph = build_graph(model, InMemorySaver())
    config = configuration()

    await graph.ainvoke(
        user_input("Transfer $1,500 to V-8812."),
        config,
    )

    snapshot = await graph.aget_state(config)
    ticket_id = snapshot.values["pending_approval"]["ticket_id"]

    result = await graph.ainvoke(
        Command(
            resume={
                "ticket_id": ticket_id,
                "decision": "REJECTED",
            }
        ),
        config,
    )

    assert result["status"] == "aborted"
    assert result["executed_tool_hashes"] == []
    assert model.calls == 1
    assert "rejected" in result["messages"][-1].content.lower()

    assert not any(
        entry["node"] == "tool_executor_node"
        for entry in result["trace"]
    )

    final_snapshot = await graph.aget_state(config)
    assert not final_snapshot.next

    print("PASS: Rejection terminates without execution or another model call.")


async def check_duplicate_failure():
    model = RepeatingModel()
    graph = build_graph(model, InMemorySaver())

    result = await graph.ainvoke(
        user_input("Check auth-service.", fault=True),
        configuration(),
    )

    assert result["status"] == "error"
    assert result["error_reason"].startswith("DUPLICATE_TOOL_CALL")
    assert result["iteration_count"] == 2
    assert model.calls == 2
    assert len(result["executed_tool_hashes"]) == 1

    print("PASS: Repeated failed call is blocked before a second execution.")


async def check_six_turn_limit():
    model = ChangingScaleModel()
    graph = build_graph(model, InMemorySaver())
    config = configuration()

    await graph.ainvoke(
        user_input("Exercise the changing-call iteration limit."),
        config,
    )

    # Approve six distinct simulated requests.
    for expected_turn in range(1, 7):
        snapshot = await graph.aget_state(config)

        assert snapshot.next == ("human_approval_gate",)
        assert snapshot.values["iteration_count"] == expected_turn

        ticket_id = snapshot.values["pending_approval"]["ticket_id"]

        result = await graph.ainvoke(
            Command(
                resume={
                    "ticket_id": ticket_id,
                    "decision": "APPROVED",
                }
            ),
            config,
        )

    assert result["status"] == "error"
    assert result["error_reason"].startswith("MAX_ITERATIONS")
    assert result["iteration_count"] == 6
    assert model.calls == 6
    assert len(result["executed_tool_hashes"]) == 6

    final_snapshot = await graph.aget_state(config)
    assert not final_snapshot.next

    print("PASS: Six-turn bound holds across approval pauses and resumes.")


async def check_memory():
    graph = build_graph(MemoryModel(), InMemorySaver())
    config = configuration()

    await graph.ainvoke(
        user_input("My name is John."),
        config,
    )

    recalled = await graph.ainvoke(
        user_input("What is my name?"),
        config,
    )

    assert recalled["messages"][-1].content == "Your name is John."

    isolated = await graph.ainvoke(
        user_input("What is my name?"),
        configuration(),
    )

    assert isolated["messages"][-1].content == "I do not have your name."

    print("PASS: Same-thread memory persists and separate threads stay isolated.")


async def main():
    await check_persistent_approval()
    await check_rejection()
    await check_duplicate_failure()
    await check_six_turn_limit()
    await check_memory()

    print(
        "Graph control checks passed. "
        "No OpenAI requests or real actions occurred."
    )


if __name__ == "__main__":
    asyncio.run(main())