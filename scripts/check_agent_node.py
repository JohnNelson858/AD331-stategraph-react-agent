"""Check the reasoning node using fake models, without OpenAI."""

import asyncio

from langchain_core.messages import AIMessage, HumanMessage

from src.agent_node import make_agent_node
from src.state import initial_state


class FakeModel:
    def __init__(self):
        self.calls = 0

    async def ainvoke(self, messages):
        self.calls += 1

        return AIMessage(
            content="",
            tool_calls=[
                {
                    "id": "call_metrics_check",
                    "name": "query_service_metrics",
                    "args": {"service_name": "auth-service"},
                    "type": "tool_call",
                }
            ],
        )


class FailingModel:
    async def ainvoke(self, messages):
        raise RuntimeError("Simulated provider failure")


async def main() -> None:
    model = FakeModel()
    node = make_agent_node(model)

    state = initial_state()
    state["messages"] = [
        HumanMessage(content="Check auth-service metrics."),
    ]

    update = await node(state)

    assert model.calls == 1
    assert update["iteration_count"] == 1
    assert update["status"] == "running"
    assert (
        update["pending_tool_calls"][0]["name"]
        == "query_service_metrics"
    )

    # The node returns updates instead of mutating incoming state.
    assert state["iteration_count"] == 0
    assert len(state["messages"]) == 1
    assert state["pending_tool_calls"] == []

    print("PASS: Tool proposal returned without mutating input state.")

    limited = initial_state()
    limited["iteration_count"] = 6

    blocked = await node(limited)

    assert blocked["status"] == "error"
    assert blocked["iteration_count"] == 6
    assert blocked["error_reason"].startswith("MAX_ITERATIONS")
    assert model.calls == 1

    print("PASS: Seventh model request blocked before invocation.")

    failing_node = make_agent_node(FailingModel())
    failed = await failing_node(initial_state())

    assert failed["status"] == "error"
    assert failed["iteration_count"] == 1
    assert failed["error_reason"] == "MODEL_ERROR: RuntimeError."

    print("PASS: Provider failure becomes a controlled state update.")
    print("Agent node checks passed. No OpenAI requests were made.")


if __name__ == "__main__":
    asyncio.run(main())