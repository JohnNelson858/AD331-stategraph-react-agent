"""Graph nodes for preparing and receiving human approval."""

from copy import deepcopy

from langgraph.types import interrupt

from src.approval import (
    create_approval_ticket,
    validate_approval_decision,
)
from src.state import AgentState
from src.tool_routing import event, policy_error


def prepare_approval_node(state: AgentState) -> dict:
    """Create a ticket that is checkpointed before the approval pause."""
    request = state.get("current_tool_call")

    if request is None:
        return policy_error(
            state,
            "prepare_approval_node",
            "MISSING_TOOL_CALL: Cannot prepare approval.",
        )

    try:
        ticket = create_approval_ticket(request)
    except (ValueError, KeyError, TypeError) as exc:
        return policy_error(
            state,
            "prepare_approval_node",
            f"APPROVAL_PREPARATION_ERROR: {type(exc).__name__}.",
        )

    return {
        "pending_approval": ticket,
        "approval_status": None,
        "status": "paused",
        "error_reason": None,
        "trace": event(
            state,
            "prepare_approval_node",
            f"Awaiting approval for {request['name']}.",
        ),
    }


def human_approval_gate(state: AgentState) -> dict:
    """Pause before execution and validate the operator's decision."""
    ticket = state.get("pending_approval")
    request = state.get("current_tool_call")

    if ticket is None or request is None:
        return policy_error(
            state,
            "human_approval_gate",
            "MISSING_APPROVAL_STATE: Cannot request approval.",
        )

    # Do not wrap interrupt() in a broad exception handler.
    # LangGraph restarts this node when it receives Command(resume=...).
    response = interrupt(
        {
            "kind": "approval_required",
            "ticket": deepcopy(ticket),
        }
    )

    try:
        decision = validate_approval_decision(
            ticket,
            request,
            response,
        )
    except (ValueError, KeyError, TypeError) as exc:
        return policy_error(
            state,
            "human_approval_gate",
            f"INVALID_APPROVAL: {type(exc).__name__}.",
        )

    return {
        "approval_status": decision,
        "status": "running",
        "error_reason": None,
        "trace": event(
            state,
            "human_approval_gate",
            f"Operator decision: {decision}.",
        ),
    }


def route_after_approval(state: AgentState) -> str:
    """Rejection terminates through recovery, without another model call."""
    if state.get("status") == "error":
        return "error_node"

    decision = state.get("approval_status")

    if decision == "APPROVED":
        return "tool_executor_node"

    if decision == "REJECTED":
        return "abort_recovery"

    return "error_node"