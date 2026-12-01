"""Setup must preserve the user's existing credentials and signing key."""

from dotenv import dotenv_values

from scripts import setup_local


def test_setup_preserves_existing_configuration(tmp_path, monkeypatch, capsys):
    (tmp_path / "scripts").mkdir()
    (tmp_path / ".env.example").write_text("OPENAI_API_KEY=\nAPP_MODE=live\n", encoding="utf-8")
    original = {
        "OPENAI_API_KEY": "test-existing-api-value",
        "APP_ACCESS_CODE": "test-existing-access-code",
        "SESSION_SECRET": "test-existing-stable-signing-key-longer-than-32",
    }
    (tmp_path / ".env").write_text("\n".join(f"{k}={v}" for k, v in original.items()) + "\n", encoding="utf-8")
    monkeypatch.setattr(setup_local, "__file__", str(tmp_path / "scripts" / "setup_local.py"))
    setup_local.main()
    values = dotenv_values(tmp_path / ".env")
    assert all(values[k] == v for k, v in original.items())
    assert values["APP_MODE"] == "live"
    output = capsys.readouterr().out
    assert all(v not in output for v in original.values())
