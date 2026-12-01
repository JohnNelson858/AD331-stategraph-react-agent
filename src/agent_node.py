"""Bounded model invocation for the state graph."""

from langchain_core.messages import AIMessage, SystemMessage

from src.circuit_breaker import (
    CircuitBreakerTripped,
    ensure_reasoning_allowed,
)
from src.model import SYSTEM_PROMPT
from src.state import AgentState


def make_agent_node(model):
    """Create a reasoning node using a live or test model."""

    def event(state: AgentState, detail: str) -> list[dict]:
        return [
            *state.get("trace", []),
            {
                "node": "agent_node",
                "detail": detail,
            },
        ]

    def failure(
        state: AgentState,
        count: int,
        reason: str,
    ) -> dict:
        return {
            "iteration_count": count,
            "status": "error",
            "error_reason": reason,
            "trace": event(state, reason),
        }

    async def agent_node(state: AgentState) -> dict:
        completed_turns = state.get("iteration_count", 0)

        # Check before spending another model request.
        try:
            ensure_reasoning_allowed(completed_turns)
        except CircuitBreakerTripped as exc:
            return failure(
                state,
                completed_turns,
                f"{exc.code}: {exc}",
            )

        current_turn = completed_turns + 1

        try:
            response = await model.ainvoke(
                [
                    SystemMessage(content=SYSTEM_PROMPT),
                    *state.get("messages", []),
                ]
            )

            if not isinstance(response, AIMessage):
                raise ValueError("Expected an AIMessage.")

            if response.invalid_tool_calls:
                raise ValueError("Model returned malformed tool calls.")

            # Defense against an unexpectedly large tool-call batch.
            if len(response.tool_calls) > 4:
                raise ValueError("Too many tool calls in one turn.")

            requests = []
            seen_ids = set()

            for call in response.tool_calls:
                call_id = call.get("id")
                name = call.get("name")
                arguments = call.get("args")

                if not isinstance(call_id, str) or not call_id.strip():
                    raise ValueError("Missing tool-call ID.")

                if call_id in seen_ids:
                    raise ValueError("Duplicate tool-call ID.")

                if not isinstance(name, str) or not name.strip():
                    raise ValueError("Missing tool name.")

                if not isinstance(arguments, dict):
                    raise ValueError("Invalid tool arguments.")

                seen_ids.add(call_id)

                requests.append(
                    {
                        "id": call_id,
                        "name": name,
                        "args": dict(arguments),
                    }
                )

        except Exception as exc:
            # Do not expose raw provider errors or credentials.
            return failure(
                state,
                current_turn,
                f"MODEL_ERROR: {type(exc).__name__}.",
            )

        return {
            "messages": [response],
            "iteration_count": current_turn,
            "pending_tool_calls": requests,
            "current_tool_call": None,
            "pending_approval": None,
            "approval_status": None,
            "status": "running" if requests else "completed",
            "error_reason": None,
            "trace": event(
                state,
                f"Turn {current_turn}: "
                f"{len(requests)} tool call(s) proposed.",
            ),
        }

    return agent_node