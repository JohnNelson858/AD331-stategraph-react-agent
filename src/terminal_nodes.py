"""Controlled termination for policy errors and rejected actions."""

import json

from langchain_core.messages import AIMessage, ToolMessage

from src.state import AgentState
from src.tool_routing import event


def cancellation_messages(
    state: AgentState,
    code: str,
    reason: str,
) -> list[ToolMessage]:
    """Close unanswered tool calls to preserve message protocol validity."""
    unanswered: dict[str, str] = {}

    for message in state.get("messages", []):
        if isinstance(message, AIMessage):
            for call in message.tool_calls:
                unanswered[call["id"]] = call["name"]

        elif isinstance(message, ToolMessage):
            unanswered.pop(message.tool_call_id, None)

    return [
        ToolMessage(
            content=json.dumps(
                {
                    "ok": False,
                    "simulated": True,
                    "error": {
                        "code": code,
                        "message": reason,
                    },
                }
            ),
            tool_call_id=call_id,
            name=tool_name,
        )
        for call_id, tool_name in unanswered.items()
    ]


def abort_recovery(state: AgentState) -> dict:
    """End a rejected workflow without another model invocation."""
    reason = (
        "The pending action and remaining queued actions were cancelled "
        "because approval was rejected."
    )

    return {
        "messages": [
            *cancellation_messages(state, "ACTION_REJECTED", reason),
            AIMessage(
                content=(
                    "Approval rejected. The pending action and remaining "
                    "queued actions were cancelled. Previously completed "
                    "simulated actions were not reversed."
                )
            ),
        ],
        "pending_tool_calls": [],
        "current_tool_call": None,
        "pending_approval": None,
        "approval_status": "REJECTED",
        "status": "aborted",
        "needs_tool_call": False,
        "error_reason": None,
        "trace": event(
            state,
            "abort_recovery",
            reason,
        ),
    }


def error_node(state: AgentState) -> dict:
    """End a failed workflow while retaining its diagnostic evidence."""
    reason = (
        state.get("error_reason")
        or "WORKFLOW_STOPPED: Runtime policy prevented further execution."
    )

    return {
        "messages": [
            *cancellation_messages(state, "WORKFLOW_STOPPED", reason),
            AIMessage(
                content=(
                    f"Workflow stopped safely. {reason} "
                    "Previously completed simulated actions were not reversed."
                )
            ),
        ],
        "pending_tool_calls": [],
        "current_tool_call": None,
        "pending_approval": None,
        "approval_status": None,
        "status": "error",
        "needs_tool_call": False,
        "error_reason": reason,
        "trace": event(
            state,
            "error_node",
            reason,
        ),
    }
