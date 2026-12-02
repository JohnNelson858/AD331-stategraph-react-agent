"""State graph topology and deterministic conditional routing."""

from langgraph.graph import END, START, StateGraph

from src.agent_node import make_agent_node
from src.approval_nodes import (
    human_approval_gate,
    prepare_approval_node,
    route_after_approval,
)
from src.state import AgentState
from src.terminal_nodes import abort_recovery, error_node
from src.tool_executor import (
    route_after_execution,
    tool_executor_node,
)
from src.tool_routing import (
    circuit_breaker_node,
    route_after_circuit,
    select_tool_node,
)


def route_after_agent(state: AgentState) -> str:
    if state.get("status") == "error":
        return "error_node"

    if state.get("needs_tool_call", False):
        return "agent_node"

    if state.get("pending_tool_calls"):
        return "select_tool_node"

    return END


def route_after_selection(state: AgentState) -> str:
    if state.get("status") == "error":
        return "error_node"

    return "circuit_breaker_node"


def route_after_preparation(state: AgentState) -> str:
    if state.get("status") == "error":
        return "error_node"

    return "human_approval_gate"


def build_graph(model, checkpointer):
    """Compile the workflow with the supplied model and checkpointer."""
    builder = StateGraph(AgentState)

    builder.add_node("agent_node", make_agent_node(model))
    builder.add_node("select_tool_node", select_tool_node)
    builder.add_node("circuit_breaker_node", circuit_breaker_node)
    builder.add_node("prepare_approval_node", prepare_approval_node)
    builder.add_node("human_approval_gate", human_approval_gate)
    builder.add_node("tool_executor_node", tool_executor_node)
    builder.add_node("abort_recovery", abort_recovery)
    builder.add_node("error_node", error_node)

    builder.add_edge(START, "agent_node")

    builder.add_conditional_edges(
        "agent_node",
        route_after_agent,
        {
            "agent_node": "agent_node",
            "error_node": "error_node",
            "select_tool_node": "select_tool_node",
            END: END,
        },
    )

    builder.add_conditional_edges(
        "select_tool_node",
        route_after_selection,
        {
            "error_node": "error_node",
            "circuit_breaker_node": "circuit_breaker_node",
        },
    )

    builder.add_conditional_edges(
        "circuit_breaker_node",
        route_after_circuit,
        {
            "error_node": "error_node",
            "prepare_approval_node": "prepare_approval_node",
            "tool_executor_node": "tool_executor_node",
        },
    )

    builder.add_conditional_edges(
        "prepare_approval_node",
        route_after_preparation,
        {
            "error_node": "error_node",
            "human_approval_gate": "human_approval_gate",
        },
    )

    builder.add_conditional_edges(
        "human_approval_gate",
        route_after_approval,
        {
            "error_node": "error_node",
            "tool_executor_node": "tool_executor_node",
            "abort_recovery": "abort_recovery",
        },
    )

    builder.add_conditional_edges(
        "tool_executor_node",
        route_after_execution,
        {
            "error_node": "error_node",
            "select_tool_node": "select_tool_node",
            "agent_node": "agent_node",
        },
    )

    builder.add_edge("abort_recovery", END)
    builder.add_edge("error_node", END)

    graph = builder.compile(checkpointer=checkpointer)

    # This counts graph-node transitions, not model reasoning turns.
    # The separate circuit-breaker policy still limits reasoning to six turns.
    return graph.with_config({"recursion_limit": 256})
