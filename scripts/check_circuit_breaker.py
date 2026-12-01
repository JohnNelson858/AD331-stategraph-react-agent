"""Local checks; no model requests or sensitive tool execution."""

from src.circuit_breaker import (
    CircuitBreakerTripped,
    ensure_reasoning_allowed,
    ensure_tool_allowed,
    record_tool_hash,
    tool_fingerprint,
)


def main() -> None:
    # Dictionary key order must not change the fingerprint.
    first = tool_fingerprint(
        "scale_kubernetes_cluster",
        {"service_name": "auth-service", "replica_count": 10},
    )
    second = tool_fingerprint(
        "scale_kubernetes_cluster",
        {"replica_count": 10, "service_name": "auth-service"},
    )
    assert first == second
    assert len(first) == 64
    print("PASS: Sorted arguments produce matching SHA-256 hashes.")

    # Schema normalization treats 1500 and 1500.0 consistently.
    assert tool_fingerprint(
        "execute_wire_transfer",
        {"recipient_id": "V-8812", "amount_usd": 1500},
    ) == tool_fingerprint(
        "execute_wire_transfer",
        {"recipient_id": "V-8812", "amount_usd": 1500.0},
    )
    print("PASS: Equivalent monetary arguments normalize consistently.")

    # Turns 1 through 6 are allowed; turn 7 is blocked.
    for completed_turns in range(6):
        ensure_reasoning_allowed(completed_turns)

    try:
        ensure_reasoning_allowed(6)
    except CircuitBreakerTripped as exc:
        assert exc.code == "MAX_ITERATIONS"
    else:
        raise AssertionError("A seventh reasoning turn was allowed.")

    print("PASS: Six-turn limit blocks the next model request.")

    # Detect A -> B -> A, not just adjacent duplicate calls.
    arguments = {"service_name": "auth-service"}
    hash_a = tool_fingerprint("query_service_metrics", arguments)
    hash_b = tool_fingerprint(
        "check_billing_balance",
        {"account_id": "ACCT-1001"},
    )

    original: list[str] = []
    history = record_tool_hash(original, hash_a)
    history = record_tool_hash(history, hash_b)
    assert original == []

    try:
        ensure_tool_allowed(
            "query_service_metrics",
            arguments,
            history,
        )
    except CircuitBreakerTripped as exc:
        assert exc.code == "DUPLICATE_TOOL_CALL"
    else:
        raise AssertionError("An alternating repeat was allowed.")

    print("PASS: Alternating repeats are blocked without state mutation.")
    print("Circuit breaker checks passed.")


if __name__ == "__main__":
    main()