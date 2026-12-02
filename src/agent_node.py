"""Bounded model invocation for the state graph."""

import re

from langchain_core.messages import AIMessage, SystemMessage

from src.circuit_breaker import (
    CircuitBreakerTripped,
    ensure_reasoning_allowed,
)
from src.model import APPROVAL_TOOL_REMINDER, SYSTEM_PROMPT
from src.state import AgentState


def asks_for_chat_approval(response: AIMessage) -> bool:
    """Recognize an approval handoff, not a general mention of HITL.

    This is a bounded reliability repair, not an authorization decision.
    All proposals still pass the normal schema, hash, and approval gates.
    """
    if isinstance(response.content, str):
        text = response.content
    else:
        text = " ".join(
            item.get("text", "") for item in response.content
            if isinstance(item, dict) and isinstance(item.get("text"), str)
        )
    patterns = (
        r"\bplease\s+(?:provide|give|grant|confirm)\b.{0,100}\b(?:approval|permission|authorization)\b",
        r"\bplease\s+(?:approve|authorize)\s+(?:this|the|that)\b",
        r"\b(?:do|would|can|could)\s+you\s+(?:approve|authorize)\b",
        r"\b(?:awaiting|waiting for)\s+(?:(?:your|human|the)\s+)?(?:approval|permission|authorization)\b",
        r"\b(?:I|we)\s+(?:need|require)\s+your\s+(?:approval|permission|authorization)\b",
        r"\b(?:I|we)\s+will\s+propose\b.{0,100}\b(?:tool\s*call|action)\b",
    )
    return any(re.search(pattern, text, re.IGNORECASE | re.DOTALL) for pattern in patterns)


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
            "needs_tool_call": False,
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
            messages = [SystemMessage(content=SYSTEM_PROMPT), *state.get("messages", [])]
            selected_model = model
            if state.get("needs_tool_call", False):
                messages.append(SystemMessage(content=APPROVAL_TOOL_REMINDER))
                # Override only this retry; later final answers remain free text.
                if hasattr(model, "bind"):
                    selected_model = model.bind(tool_choice="required")
            response = await selected_model.ainvoke(messages)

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

        if not requests and state.get("needs_tool_call", False):
            return failure(
                state, current_turn,
                "MISSING_TOOL_PROPOSAL: The model did not emit the function call needed for an approval card.",
            )

        needs_repair = not requests and asks_for_chat_approval(response)

        return {
            "messages": [response],
            "iteration_count": current_turn,
            "pending_tool_calls": requests,
            "current_tool_call": None,
            "pending_approval": None,
            "approval_status": None,
            "status": "running" if requests or needs_repair else "completed",
            "needs_tool_call": needs_repair,
            "error_reason": None,
            "trace": event(
                state,
                f"Turn {current_turn}: " + (
                    "Approval requested in prose; retrying for a structured tool proposal."
                    if needs_repair else f"{len(requests)} tool call(s) proposed."
                ),
            ),
        }

    return agent_node
