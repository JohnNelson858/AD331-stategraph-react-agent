"""Preserve existing .env values and generate missing local web secrets."""

import secrets
from pathlib import Path

from dotenv import dotenv_values, set_key


def main():
    root = Path(__file__).resolve().parents[1]
    path = root / ".env"
    if not path.exists():
        path.write_text((root / ".env.example").read_text(encoding="utf-8-sig"), encoding="utf-8")
    values = dotenv_values(path, encoding="utf-8-sig")
    for key in ("APP_ACCESS_CODE", "SESSION_SECRET"):
        if not values.get(key):
            set_key(str(path), key, secrets.token_urlsafe(32), quote_mode="never")
    for key, default in (("APP_MODE", "live"), ("COOKIE_SECURE", "false"), ("CHECKPOINT_DB", "data/checkpoints.db")):
        if not values.get(key):
            set_key(str(path), key, default, quote_mode="never")
    print("Local configuration ready. Existing values were preserved; no secrets displayed.")


if __name__ == "__main__":
    main()
