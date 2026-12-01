"""Regressions for numeric coercion, cookies, unknown tools, and races."""

from uuid import uuid4
from unittest.mock import patch

import pytest

from scripts.check_service import main as service_checks
from src.circuit_breaker import normalize_arguments
from src.web_security import WebSecurity


@pytest.mark.parametrize("amount", [True, False, "1500", -1, 0, float("inf"), float("nan"), 1500.001])
def test_invalid_transfer_arguments_rejected(amount):
    with pytest.raises(ValueError):
        normalize_arguments("execute_wire_transfer", {"recipient_id": "V-8812", "amount_usd": amount})


@pytest.mark.parametrize("amount", [1500, 1500.0])
def test_valid_numeric_amounts_accepted(amount):
    assert normalize_arguments("execute_wire_transfer", {"recipient_id": "V-8812", "amount_usd": amount})["amount_usd"] == 1500.0


def test_unknown_tools_and_extra_arguments_rejected():
    with pytest.raises(ValueError):
        normalize_arguments("delete_everything", {})
    with pytest.raises(ValueError):
        normalize_arguments("query_service_metrics", {"service_name": "auth-service", "approved": True})


@pytest.mark.parametrize("token", ["", "bad", "a.b.c", "é.abc", None, "a." + "x" * 2200])
def test_malformed_session_cookies_fail_closed(token):
    assert WebSecurity().read_session(token) is None


def test_signed_cookie_tampering_and_expiration():
    security = WebSecurity()
    thread = uuid4().hex
    token = security.issue_session(thread)
    assert security.read_session(token) == thread
    assert security.read_session(token[:-1] + ("0" if token[-1] != "0" else "1")) is None
    with patch("src.web_security.time.time", return_value=0):
        expired = security.issue_session(thread)
    assert security.read_session(expired) is None


async def test_concurrent_requests_and_stale_decisions():
    await service_checks()
