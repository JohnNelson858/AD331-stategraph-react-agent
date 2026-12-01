"""Deterministic limits checked before model and tool execution."""

import hashlib
import json
from typing import Any

from src.tools import TOOL_REGISTRY


MAX_ITERATIONS = 6
HASH_WINDOW_SIZE = 12


class CircuitBreakerTripped(RuntimeError):
    """A runtime policy blocked further execution."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def ensure_reasoning_allowed(iteration_count: int) -> None:
    """Check BEFORE making another model request."""
    if type(iteration_count) is not int or iteration_count < 0:
        raise ValueError("Iteration count must be a nonnegative integer.")

    if iteration_count >= MAX_ITERATIONS:
        raise CircuitBreakerTripped(
            "MAX_ITERATIONS",
            f"Stopped after {MAX_ITERATIONS} reasoning turns.",
        )


def normalize_arguments(
    tool_name: str,
    arguments: dict[str, Any],
) -> dict[str, Any]:
    """Validate arguments against the registered tool's schema."""
    if tool_name not in TOOL_REGISTRY:
        raise ValueError(f"Unknown tool: {tool_name}")

    if not isinstance(arguments, dict):
        raise ValueError("Tool arguments must be a dictionary.")

    schema = TOOL_REGISTRY[tool_name].args_schema

    if schema is None or not hasattr(schema, "model_validate"):
        raise ValueError("Tool has no supported validation schema.")

    # Reject extra arguments instead of silently discarding them.
    unknown = set(arguments) - set(schema.model_fields)

    if unknown:
        raise ValueError(
            f"Unexpected arguments: {', '.join(sorted(unknown))}"
        )

    validated = schema.model_validate(arguments)
    return validated.model_dump(mode="json")


def tool_fingerprint(
    tool_name: str,
    arguments: dict[str, Any],
) -> str:
    """Hash tool name and normalized arguments in canonical JSON."""
    normalized = normalize_arguments(tool_name, arguments)

    payload = json.dumps(
        {
            "tool_name": tool_name,
            "arguments": normalized,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )

    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def ensure_tool_allowed(
    tool_name: str,
    arguments: dict[str, Any],
    executed_tool_hashes: list[str],
) -> str:
    """Return the fingerprint, or reject a recently attempted call."""
    fingerprint = tool_fingerprint(tool_name, arguments)
    recent = executed_tool_hashes[-HASH_WINDOW_SIZE:]

    if fingerprint in recent:
        raise CircuitBreakerTripped(
            "DUPLICATE_TOOL_CALL",
            f"Repeated call blocked: {tool_name}",
        )

    return fingerprint


def record_tool_hash(
    executed_tool_hashes: list[str],
    fingerprint: str,
) -> list[str]:
    """Return updated history without modifying the input list."""
    return [
        *executed_tool_hashes,
        fingerprint,
    ][-HASH_WINDOW_SIZE:]