"""Verify checkpoint persistence and thread isolation without OpenAI."""

import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from langchain_core.messages import HumanMessage
from langgraph.graph import END, START, StateGraph

from src.checkpoint import open_checkpointer
from src.state import AgentState, initial_state


def build_probe(checkpointer):
    """Build a minimal graph solely to check storage."""
    builder = StateGraph(AgentState)

    builder.add_node(
        "checkpoint_probe",
        lambda state: {"status": "completed"},
    )

    builder.add_edge(START, "checkpoint_probe")
    builder.add_edge("checkpoint_probe", END)

    return builder.compile(checkpointer=checkpointer)


async def main() -> None:
    config = {
        "configurable": {
            "thread_id": f"checkpoint-check-{uuid4().hex}",
        },
    }

    with TemporaryDirectory() as directory:
        database_path = Path(directory) / "checkpoints.db"

        async with open_checkpointer(database_path) as saver:
            graph = build_probe(saver)

            state = initial_state()
            state["messages"] = [
                HumanMessage(content="My name is John."),
            ]

            await graph.ainvoke(state, config)

            snapshot = await graph.aget_state(config)

            assert snapshot.values["status"] == "completed"
            assert (
                snapshot.values["messages"][0].content
                == "My name is John."
            )

            print("PASS: Conversation state saved to SQLite.")

        # The first connection has closed. Open a fresh connection.
        async with open_checkpointer(database_path) as saver:
            graph = build_probe(saver)
            restored = await graph.aget_state(config)

            assert (
                restored.values["messages"][0].content
                == "My name is John."
            )
            assert restored.values["status"] == "completed"

            print("PASS: State restored after reopening the database.")

            other_config = {
                "configurable": {
                    "thread_id": f"other-thread-{uuid4().hex}",
                },
            }

            unrelated = await graph.aget_state(other_config)
            assert not unrelated.values

            print("PASS: Another thread cannot see this conversation.")

    print("Checkpoint storage checks passed. No OpenAI requests were made.")


if __name__ == "__main__":
    asyncio.run(main())