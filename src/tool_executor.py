"""Execute validated tool calls behind runtime approval checks."""

import json
from time import perf_counter

from langchain_core.messages import ToolMessage

from src.approval import validate_approval_decision
from src.circuit_breaker import (
    CircuitBreakerTripped,
    ensure_tool_allowed,
    normalize_arguments,
    record_tool_hash,
)
from src.state import AgentState
from src.tool_routing import policy_error
from src.tools import TOOL_REGISTRY


async def tool_executor_node(state: AgentState) -> dict:
    """Execute one allowed call and return its observation."""
    request = state.get("current_tool_call")

    if request is None:
        return policy_error(
            state,
            "tool_executor_node",
            "MISSING_TOOL_CALL: Cannot execute.",
        )

    try:
        name = request["name"]
        arguments = normalize_arguments(name, request["args"])

        fingerprint = ensure_tool_allowed(
            name,
            arguments,
            state.get("executed_tool_hashes", []),
        )

        definition = TOOL_REGISTRY[name]
        sensitive = (definition.metadata or {}).get("is_sensitive")

        if type(sensitive) is not bool:
            raise ValueError("Missing tool sensitivity classification.")

        if sensitive:
            ticket = state.get("pending_approval")

            if ticket is None:
                raise ValueError("Sensitive action has no approval ticket.")

            if state.get("approval_status") != "APPROVED":
                raise ValueError("Sensitive action was not approved.")

            validate_approval_decision(
                ticket,
                request,
                {
                    "ticket_id": ticket["ticket_id"],
                    "decision": "APPROVED",
                },
            )

    except CircuitBreakerTripped as exc:
        return policy_error(
            state,
            "tool_executor_node",
            f"{exc.code}: {exc}",
        )
    except (ValueError, KeyError, TypeError) as exc:
        return policy_error(
            state,
            "tool_executor_node",
            f"EXECUTION_POLICY_ERROR: {type(exc).__name__}.",
        )

    started = perf_counter()
    try:
        if state.get("fault_injection", False) and not sensitive:
            result = {
                "ok": False,
                "simulated": True,
                "error": {
                    "code": "INJECTED_FAILURE",
                    "message": "Classroom circuit-breaker test failure.",
                },
            }
        else:
            result = await definition.ainvoke(arguments)

        if not isinstance(result, dict):
            raise TypeError("Expected a dictionary tool result.")

        content = json.dumps(
            result,
            ensure_ascii=False,
            allow_nan=False,
        )

    except Exception as exc:
        result = {
            "ok": False,
            "simulated": True,
            "error": {
                "code": "TOOL_FAILED",
                "message": (
                    f"Tool invocation failed ({type(exc).__name__})."
                ),
            },
        }
        content = json.dumps(result)

    succeeded = result.get("ok") is True

    return {
        "messages": [
            ToolMessage(
                content=content,
                tool_call_id=request["id"],
                name=name,
            ),
        ],
        "executed_tool_hashes": record_tool_hash(
            state.get("executed_tool_hashes", []),
            fingerprint,
        ),
        "current_tool_call": None,
        "pending_approval": None,
        "approval_status": None,
        "status": "running",
        "error_reason": None,
        "trace": [
            *state.get("trace", []),
            {
                "node": "tool_executor_node",
                "detail": (
                    f"{name}: "
                    + ("succeeded." if succeeded else "returned an error.")
                ),
                "tool_name": name,
                "arguments": arguments,
                "fingerprint": fingerprint,
                "tool_call_id": request["id"],
                "latency_ms": round((perf_counter() - started) * 1000),
                "result": result,
            },
        ],
    }


def route_after_execution(state: AgentState) -> str:
    """Process remaining calls or return to the reasoning node."""
    if state.get("status") == "error":
        return "error_node"

    if state.get("pending_tool_calls"):
        return "select_tool_node"

    return "agent_node"
