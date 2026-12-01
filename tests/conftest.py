"""Test-only settings: no real credentials and no live model calls."""

import pytest


@pytest.fixture(autouse=True)
def test_environment(monkeypatch):
    monkeypatch.setenv("APP_ACCESS_CODE", "classroom-test-access-code")
    monkeypatch.setenv("SESSION_SECRET", "test-session-secret-which-is-longer-than-32-characters")
    monkeypatch.setenv("OPENAI_API_KEY", "test-only-not-a-real-key")
    monkeypatch.setenv("COOKIE_SECURE", "false")
    monkeypatch.setenv("APP_MODE", "demo")
