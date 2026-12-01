"""Select tool calls and route them through runtime policies."""

from copy import deepcopy

from src.circuit_breaker import (
    CircuitBreakerTripped,
    ensure_tool_allowed,
    normalize_arguments,
)
from src.state import AgentState
from src.tools import TOOL_REGISTRY


def event(
    state: AgentState,
    node: str,
    detail: str,
) -> list[dict]:
    """Return a new trace without modifying checkpointed state."""
    return [
        *state.get("trace", []),
        {"node": node, "detail": detail},
    ]


def policy_error(
    state: AgentState,
    node: str,
    reason: str,
) -> dict:
    return {
        "status": "error",
        "error_reason": reason,
        "trace": event(state, node, reason),
    }


def select_tool_node(state: AgentState) -> dict:
    """Take one proposed call from the queue."""
    queue = state.get("pending_tool_calls", [])

    if not queue:
        return policy_error(
            state,
            "select_tool_node",
            "EMPTY_TOOL_QUEUE: No tool call is available.",
        )

    request = deepcopy(queue[0])

    return {
        "current_tool_call": request,
        "pending_tool_calls": deepcopy(queue[1:]),
        "pending_approval": None,
        "approval_status": None,
        "status": "running",
        "error_reason": None,
        "trace": event(
            state,
            "select_tool_node",
            f"Selected {request['name']}.",
        ),
    }


def circuit_breaker_node(state: AgentState) -> dict:
    """Validate the selected call and reject recent repeats."""
    request = state.get("current_tool_call")

    if request is None:
        return policy_error(
            state,
            "circuit_breaker_node",
            "MISSING_TOOL_CALL: No tool call was selected.",
        )

    try:
        normalized = normalize_arguments(
            request["name"],
            request["args"],
        )

        ensure_tool_allowed(
            request["name"],
            normalized,
            state.get("executed_tool_hashes", []),
        )

        definition = TOOL_REGISTRY[request["name"]]
        sensitive = (definition.metadata or {}).get("is_sensitive")

        # Missing classification must never default to safe.
        if type(sensitive) is not bool:
            raise ValueError("Tool sensitivity classification is missing.")

    except CircuitBreakerTripped as exc:
        return policy_error(
            state,
            "circuit_breaker_node",
            f"{exc.code}: {exc}",
        )
    except (ValueError, KeyError, TypeError) as exc:
        return policy_error(
            state,
            "circuit_breaker_node",
            f"TOOL_POLICY_ERROR: {type(exc).__name__}.",
        )

    return {
        "current_tool_call": {
            **request,
            "args": normalized,
        },
        "status": "running",
        "error_reason": None,
        "trace": event(
            state,
            "circuit_breaker_node",
            "Arguments validated; "
            + ("human approval required." if sensitive else "read-only call."),
        ),
    }


def route_after_circuit(state: AgentState) -> str:
    """Choose the next node using trusted application metadata."""
    if state.get("status") == "error":
        return "error_node"

    request = state.get("current_tool_call")

    if request is None:
        return "error_node"

    definition = TOOL_REGISTRY.get(request["name"])

    if definition is None:
        return "error_node"

    sensitive = (definition.metadata or {}).get("is_sensitive")

    if sensitive is True:
        return "prepare_approval_node"

    if sensitive is False:
        return "tool_executor_node"

    return "error_node"