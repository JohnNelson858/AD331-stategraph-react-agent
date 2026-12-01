"""Independent bounds, normalization, and real failure-loop integration."""

from uuid import uuid4

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from scripts.check_graph_controls import ChangingScaleModel, check_six_turn_limit
from src.circuit_breaker import CircuitBreakerTripped, ensure_reasoning_allowed, ensure_tool_allowed, tool_fingerprint
from src.demo_model import RepeatingMetricsModel
from src.graph import build_graph
from tests.test_graph_flow import fresh


@pytest.mark.parametrize("count", range(6))
def test_six_turns_are_allowed(count):
    ensure_reasoning_allowed(count)


def test_seventh_turn_blocked_before_invocation():
    with pytest.raises(CircuitBreakerTripped, match="Stopped after 6"):
        ensure_reasoning_allowed(6)


def test_sorted_argument_hash_and_numeric_normalization():
    assert tool_fingerprint("scale_kubernetes_cluster", {"service_name": "auth-service", "replica_count": 10}) == tool_fingerprint("scale_kubernetes_cluster", {"replica_count": 10, "service_name": "auth-service"})
    assert tool_fingerprint("execute_wire_transfer", {"recipient_id": "V-8812", "amount_usd": 1500}) == tool_fingerprint("execute_wire_transfer", {"amount_usd": 1500.0, "recipient_id": "V-8812"})


def test_alternating_repeat_is_blocked():
    args = {"service_name": "auth-service"}
    history = [tool_fingerprint("query_service_metrics", args), tool_fingerprint("check_billing_balance", {"account_id": "ACCT-1001"})]
    with pytest.raises(CircuitBreakerTripped):
        ensure_tool_allowed("query_service_metrics", args, history)


async def test_failed_tool_repetition_trips_real_graph():
    state = fresh("Repeat failing metrics.")
    state["fault_injection"] = True
    result = await build_graph(RepeatingMetricsModel(), InMemorySaver()).ainvoke(state, {"configurable": {"thread_id": uuid4().hex}})
    assert result["status"] == "error"
    assert result["error_reason"].startswith("DUPLICATE_TOOL_CALL")
    assert len(result["executed_tool_hashes"]) == 1
    assert result["iteration_count"] == 2


async def test_distinct_calls_still_hit_six_turn_limit_across_pauses():
    await check_six_turn_limit()
