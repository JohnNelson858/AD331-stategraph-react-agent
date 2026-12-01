"""Check the executor using classroom simulation tools only."""

import asyncio
import json
from copy import deepcopy
from uuid import uuid4

from src.approval import create_approval_ticket
from src.state import initial_state
from src.tool_executor import tool_executor_node


def make_state(name, arguments):
    state = initial_state()
    state["current_tool_call"] = {
        "id": f"call_{uuid4().hex}",
        "name": name,
        "args": arguments,
    }
    return state


async def main() -> None:
    safe = make_state(
        "query_service_metrics",
        {"service_name": "auth-service"},
    )
    before = deepcopy(safe)

    update = await tool_executor_node(safe)
    observation = json.loads(update["messages"][0].content)

    assert observation["ok"] is True
    assert observation["error_rate_percent"] == 7.2
    assert len(update["executed_tool_hashes"]) == 1
    assert safe == before

    print("PASS: Safe tool executes without mutating input state.")

    sensitive = make_state(
        "execute_wire_transfer",
        {
            "recipient_id": "V-8812",
            "amount_usd": 1500,
        },
    )

    blocked = await tool_executor_node(sensitive)

    assert blocked["status"] == "error"
    assert not blocked.get("messages")
    assert sensitive["executed_tool_hashes"] == []

    print("PASS: Sensitive tool is blocked without approval.")

    approved = deepcopy(sensitive)
    approved["pending_approval"] = create_approval_ticket(
        approved["current_tool_call"]
    )
    approved["approval_status"] = "APPROVED"

    executed = await tool_executor_node(approved)
    observation = json.loads(executed["messages"][0].content)

    assert observation["ok"] is True
    assert observation["simulated"] is True
    assert observation["amount_usd"] == "1500.00"
    assert executed["pending_approval"] is None
    assert executed["approval_status"] is None
    assert executed["current_tool_call"] is None

    print("PASS: Exact approval permits the simulated action.")

    replay = deepcopy(approved)
    replay["executed_tool_hashes"] = executed["executed_tool_hashes"]

    blocked = await tool_executor_node(replay)

    assert blocked["status"] == "error"
    assert blocked["error_reason"].startswith("DUPLICATE_TOOL_CALL")
    assert not blocked.get("messages")

    print("PASS: Repeated execution is blocked.")

    failing = deepcopy(safe)
    failing["fault_injection"] = True

    failed = await tool_executor_node(failing)
    observation = json.loads(failed["messages"][0].content)

    assert observation["ok"] is False
    assert observation["error"]["code"] == "INJECTED_FAILURE"
    assert len(failed["executed_tool_hashes"]) == 1

    print("PASS: Failed attempts remain in fingerprint history.")
    print("Executor checks passed. No OpenAI requests or real actions occurred.")


if __name__ == "__main__":
    asyncio.run(main())