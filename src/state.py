"""Shared state carried between the agent's graph nodes."""

from typing import Annotated, Any, Literal, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


class ToolRequest(TypedDict):
    """One tool call proposed by the model."""

    id: str
    name: str
    args: dict[str, Any]


class ApprovalTicket(TypedDict):
    """Approval bound to one specific proposed action."""

    ticket_id: str
    tool_call_id: str
    tool_name: str
    arguments: dict[str, Any]
    fingerprint: str
    risk: str


class AgentState(TypedDict, total=False):
    """Checkpointed conversation and execution state."""

    # add_messages merges new messages into conversation history.
    messages: Annotated[list[AnyMessage], add_messages]

    # These limits apply to the current user-request workflow.
    run_id: str
    iteration_count: int
    executed_tool_hashes: list[str]

    # Tool calls are processed individually, including approval.
    pending_tool_calls: list[ToolRequest]
    current_tool_call: ToolRequest | None

    # Approval belongs to the exact action described in the ticket.
    pending_approval: ApprovalTicket | None
    approval_status: Literal["APPROVED", "REJECTED"] | None

    status: Literal[
        "ready",
        "running",
        "paused",
        "completed",
        "aborted",
        "error",
    ]
    error_reason: str | None

    # Execution events for the web interface's node inspector.
    trace: list[dict[str, Any]]

    # Enables the classroom circuit-breaker demonstration.
    fault_injection: bool

    # Bounded repair when the model asks for approval in prose, not a tool call.
    needs_tool_call: bool


def initial_state() -> AgentState:
    """Return fresh state for a newly created conversation thread."""

    return {
        "messages": [],
        "run_id": "",
        "iteration_count": 0,
        "executed_tool_hashes": [],
        "pending_tool_calls": [],
        "current_tool_call": None,
        "pending_approval": None,
        "approval_status": None,
        "status": "ready",
        "error_reason": None,
        "trace": [],
        "fault_injection": False,
        "needs_tool_call": False,
    }
