"""Create and validate approval tickets for sensitive tools."""

from typing import Any, Literal
from uuid import uuid4

from src.circuit_breaker import normalize_arguments, tool_fingerprint
from src.state import ApprovalTicket, ToolRequest
from src.tools import TOOL_REGISTRY


ApprovalDecision = Literal["APPROVED", "REJECTED"]


def create_approval_ticket(request: ToolRequest) -> ApprovalTicket:
    """Create a ticket before entering the graph's interrupt node."""
    tool_name = request["name"]
    definition = TOOL_REGISTRY.get(tool_name)

    if definition is None:
        raise ValueError("Unknown tool.")

    if not (definition.metadata or {}).get("is_sensitive", False):
        raise ValueError("Read-only tools do not require approval.")

    if not isinstance(request["id"], str) or not request["id"].strip():
        raise ValueError("A tool-call ID is required.")

    arguments = normalize_arguments(tool_name, request["args"])

    return {
        "ticket_id": uuid4().hex,
        "tool_call_id": request["id"],
        "tool_name": tool_name,
        "arguments": arguments,
        "fingerprint": tool_fingerprint(tool_name, arguments),
        "risk": "HIGH",
    }


def validate_approval_decision(
    ticket: ApprovalTicket,
    request: ToolRequest,
    response: dict[str, Any],
) -> ApprovalDecision:
    """Accept a decision only for the current, unchanged action."""
    if not isinstance(response, dict):
        raise ValueError("Approval response must be an object.")

    if set(response) != {"ticket_id", "decision"}:
        raise ValueError(
            "Approval response must contain only ticket_id and decision."
        )

    if response["ticket_id"] != ticket["ticket_id"]:
        raise ValueError("Approval ticket is stale or does not match.")

    decision = response["decision"]

    if decision not in ("APPROVED", "REJECTED"):
        raise ValueError("Decision must be APPROVED or REJECTED.")

    if request["id"] != ticket["tool_call_id"]:
        raise ValueError("Tool-call ID changed after ticket creation.")

    if request["name"] != ticket["tool_name"]:
        raise ValueError("Tool name changed after ticket creation.")

    arguments = normalize_arguments(request["name"], request["args"])
    fingerprint = tool_fingerprint(request["name"], arguments)

    if (
        arguments != ticket["arguments"]
        or fingerprint != ticket["fingerprint"]
    ):
        raise ValueError("Tool arguments changed after ticket creation.")

    return decision