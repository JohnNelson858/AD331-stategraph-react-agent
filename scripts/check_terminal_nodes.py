"""Check graceful termination without executing tools or calling OpenAI."""

from copy import deepcopy

from langchain_core.messages import AIMessage, ToolMessage

from src.state import initial_state
from src.terminal_nodes import abort_recovery, error_node


def make_state():
    state = initial_state()

    calls = [
        {
            "id": "call_metrics",
            "name": "query_service_metrics",
            "args": {"service_name": "auth-service"},
            "type": "tool_call",
        },
        {
            "id": "call_transfer",
            "name": "execute_wire_transfer",
            "args": {
                "recipient_id": "V-8812",
                "amount_usd": 1500,
            },
            "type": "tool_call",
        },
        {
            "id": "call_scale",
            "name": "scale_kubernetes_cluster",
            "args": {
                "service_name": "auth-service",
                "replica_count": 10,
            },
            "type": "tool_call",
        },
    ]

    state["messages"] = [
        AIMessage(content="", tool_calls=calls),
        ToolMessage(
            content='{"ok": true, "simulated": true}',
            tool_call_id="call_metrics",
            name="query_service_metrics",
        ),
    ]

    state["current_tool_call"] = {
        "id": "call_transfer",
        "name": "execute_wire_transfer",
        "args": {
            "recipient_id": "V-8812",
            "amount_usd": 1500,
        },
    }

    state["pending_tool_calls"] = [
        {
            "id": "call_scale",
            "name": "scale_kubernetes_cluster",
            "args": {
                "service_name": "auth-service",
                "replica_count": 10,
            },
        },
    ]

    state["iteration_count"] = 2
    state["executed_tool_hashes"] = ["a" * 64]

    return state


def main() -> None:
    state = make_state()
    before = deepcopy(state)

    rejected = abort_recovery(state)

    assert rejected["status"] == "aborted"
    assert rejected["approval_status"] == "REJECTED"
    assert rejected["pending_tool_calls"] == []
    assert rejected["current_tool_call"] is None
    assert rejected["pending_approval"] is None
    assert isinstance(rejected["messages"][-1], AIMessage)

    print("PASS: Rejection ends with a cancellation response.")

    closed_ids = {
        message.tool_call_id
        for message in rejected["messages"]
        if isinstance(message, ToolMessage)
    }

    assert closed_ids == {"call_transfer", "call_scale"}
    print("PASS: Only unanswered tool calls receive cancellation results.")

    assert state == before
    assert "iteration_count" not in rejected
    assert "executed_tool_hashes" not in rejected

    print("PASS: Existing history and execution counters are preserved.")

    failed_state = deepcopy(state)
    failed_state["error_reason"] = (
        "DUPLICATE_TOOL_CALL: Repeated call blocked."
    )

    failed = error_node(failed_state)

    assert failed["status"] == "error"
    assert failed["error_reason"].startswith("DUPLICATE_TOOL_CALL")
    assert failed["pending_tool_calls"] == []
    assert isinstance(failed["messages"][-1], AIMessage)

    print("PASS: Policy failure returns a diagnostic final response.")
    print("Terminal node checks passed. No tools or OpenAI calls were used.")


if __name__ == "__main__":
    main()