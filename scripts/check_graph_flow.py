"""Exercise the complete safe-tool graph without OpenAI."""

import asyncio
import json
from uuid import uuid4

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver

from src.graph import build_graph
from src.state import initial_state


class MetricsModel:
    """Deterministic stand-in for the model during this check."""

    def __init__(self):
        self.calls = 0

    async def ainvoke(self, messages):
        self.calls += 1

        if isinstance(messages[-1], ToolMessage):
            observation = json.loads(messages[-1].content)

            return AIMessage(
                content=(
                    "The simulated auth-service baseline error rate is "
                    f"{observation['error_rate_percent']}%, with "
                    f"{observation['replica_count']} replicas."
                )
            )

        return AIMessage(
            content="",
            tool_calls=[
                {
                    "id": "call_metrics_flow",
                    "name": "query_service_metrics",
                    "args": {"service_name": "auth-service"},
                    "type": "tool_call",
                },
            ],
        )


async def main() -> None:
    model = MetricsModel()
    graph = build_graph(model, InMemorySaver())

    required_nodes = {
        "agent_node",
        "select_tool_node",
        "circuit_breaker_node",
        "prepare_approval_node",
        "human_approval_gate",
        "tool_executor_node",
        "abort_recovery",
        "error_node",
    }

    assert required_nodes <= set(graph.get_graph().nodes)
    print("PASS: All eight workflow nodes are registered.")

    config = {
        "configurable": {
            "thread_id": uuid4().hex,
        },
    }

    state = initial_state()
    state["messages"] = [
        HumanMessage(content="Check auth-service metrics."),
    ]

    result = await graph.ainvoke(state, config)

    assert result["status"] == "completed"
    assert result["iteration_count"] == 2
    assert model.calls == 2
    assert len(result["executed_tool_hashes"]) == 1

    visited = [entry["node"] for entry in result["trace"]]

    assert visited == [
        "agent_node",
        "select_tool_node",
        "circuit_breaker_node",
        "tool_executor_node",
        "agent_node",
    ]

    print("PASS: Safe workflow completes without human interruption.")

    observations = [
        message
        for message in result["messages"]
        if isinstance(message, ToolMessage)
    ]

    assert len(observations) == 1
    assert observations[0].tool_call_id == "call_metrics_flow"
    assert "7.2%" in result["messages"][-1].content

    print("PASS: Matching tool result feeds the final answer.")

    snapshot = await graph.aget_state(config)

    assert not snapshot.next
    assert snapshot.values["status"] == "completed"
    assert snapshot.values["iteration_count"] == 2

    print("PASS: Completed workflow state is checkpointed.")
    print("Graph flow checks passed. No OpenAI requests were made.")


if __name__ == "__main__":
    asyncio.run(main())