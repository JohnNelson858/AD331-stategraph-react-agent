"""Check routing without executing tools or calling OpenAI."""

from copy import deepcopy

from src.circuit_breaker import tool_fingerprint
from src.state import initial_state
from src.tool_routing import (
    circuit_breaker_node,
    route_after_circuit,
    select_tool_node,
)


def route_request(request, hashes=None):
    original = initial_state()
    original["pending_tool_calls"] = [deepcopy(request)]
    original["executed_tool_hashes"] = list(hashes or [])

    before = deepcopy(original)

    selected = {
        **original,
        **select_tool_node(original),
    }

    checked = {
        **selected,
        **circuit_breaker_node(selected),
    }

    assert original == before

    return checked, route_after_circuit(checked)


def main() -> None:
    safe_request = {
        "id": "call_safe",
        "name": "query_service_metrics",
        "args": {"service_name": "auth-service"},
    }

    checked, destination = route_request(safe_request)

    assert checked["status"] == "running"
    assert destination == "tool_executor_node"
    print("PASS: Safe query routes directly toward execution.")

    sensitive_request = {
        "id": "call_sensitive",
        "name": "execute_wire_transfer",
        "args": {
            "recipient_id": "V-8812",
            "amount_usd": 1500,
        },
    }

    checked, destination = route_request(sensitive_request)

    assert destination == "prepare_approval_node"
    print("PASS: Sensitive action routes toward human approval.")

    fingerprint = tool_fingerprint(
        safe_request["name"],
        safe_request["args"],
    )

    checked, destination = route_request(
        safe_request,
        [fingerprint],
    )

    assert destination == "error_node"
    assert checked["error_reason"].startswith("DUPLICATE_TOOL_CALL")
    print("PASS: Repeated call routes to controlled termination.")

    unknown_request = {
        "id": "call_unknown",
        "name": "delete_everything",
        "args": {},
    }

    checked, destination = route_request(unknown_request)

    assert destination == "error_node"
    print("PASS: Unknown tools are blocked.")

    print("Tool routing checks passed. No actions were executed.")


if __name__ == "__main__":
    main()