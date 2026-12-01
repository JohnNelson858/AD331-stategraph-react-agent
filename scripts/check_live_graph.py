"""Verify the graph with the configured live OpenAI model."""

import asyncio
from uuid import uuid4

from langchain_core.messages import HumanMessage, ToolMessage

from src.checkpoint import open_checkpointer
from src.graph import build_graph
from src.model import create_model
from src.state import initial_state


async def run_turn(graph, config, prompt):
    state = initial_state()
    state["run_id"] = uuid4().hex
    state["status"] = "running"
    state["messages"] = [HumanMessage(content=prompt)]

    result = await graph.ainvoke(state, config)

    if result.get("__interrupt__"):
        raise RuntimeError(
            "Unexpected approval pause. No action was approved."
        )

    if result.get("status") != "completed":
        raise RuntimeError(
            result.get("error_reason") or "Workflow did not complete."
        )

    return result


async def main():
    config = {
        "configurable": {
            "thread_id": f"live-check-{uuid4().hex}",
        },
    }

    async with open_checkpointer() as saver:
        graph = build_graph(create_model(), saver)

        metrics = await run_turn(
            graph,
            config,
            (
                "Use query_service_metrics to check auth-service. "
                "Report its simulated baseline error rate and replica count. "
                "Do not request any changes."
            ),
        )

        observations = [
            message
            for message in metrics["messages"]
            if isinstance(message, ToolMessage)
            and message.name == "query_service_metrics"
        ]

        assert observations, "The model did not invoke the metrics tool."

        print("METRICS ANSWER:")
        print(metrics["messages"][-1].content)
        print()
        print("PASS: Live model completed the safe-tool workflow.")
        print()

        await run_turn(
            graph,
            config,
            "My name is John. Remember it for this conversation.",
        )

        recalled = await run_turn(
            graph,
            config,
            "What is my name? Answer in one sentence.",
        )

        answer = str(recalled["messages"][-1].content)

        print("MEMORY ANSWER:")
        print(answer)
        print()

        assert "john" in answer.lower(), (
            "The live model did not recall the supplied name."
        )

        print("PASS: Live model recalled the name on the same thread.")

        snapshot = await graph.aget_state(config)

        assert not snapshot.next
        assert snapshot.values["status"] == "completed"

        print("PASS: Live conversation is saved in SQLite.")
        print("Live graph checks passed.")


if __name__ == "__main__":
    asyncio.run(main())