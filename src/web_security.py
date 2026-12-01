"""Access-code verification and signed conversation cookies."""

import base64
import hashlib
import hmac
import json
import os
import time
from pathlib import Path
from uuid import UUID

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SESSION_MAX_AGE = 7 * 24 * 60 * 60


class WebSecurity:
    def __init__(self):
        load_dotenv(PROJECT_ROOT / ".env")

        self._access_code = os.getenv("APP_ACCESS_CODE", "").strip()
        self._secret = os.getenv("SESSION_SECRET", "").strip()

        if len(self._access_code) < 12:
            raise ValueError("APP_ACCESS_CODE must contain at least 12 characters.")

        if len(self._secret) < 32:
            raise ValueError("SESSION_SECRET must contain at least 32 characters.")

    def valid_access_code(self, candidate: str) -> bool:
        if not isinstance(candidate, str) or len(candidate) > 512:
            return False

        return hmac.compare_digest(
            candidate.encode("utf-8"),
            self._access_code.encode("utf-8"),
        )

    def signature(self, payload: str) -> str:
        return hmac.new(
            self._secret.encode("utf-8"),
            payload.encode("ascii"),
            hashlib.sha256,
        ).hexdigest()

    @staticmethod
    def valid_thread_id(thread_id) -> bool:
        if not isinstance(thread_id, str):
            return False

        try:
            return UUID(thread_id).hex == thread_id
        except ValueError:
            return False

    def issue_session(self, thread_id: str) -> str:
        if not self.valid_thread_id(thread_id):
            raise ValueError("Invalid conversation ID.")

        payload = {
            "thread_id": thread_id,
            "expires_at": int(time.time()) + SESSION_MAX_AGE,
        }

        encoded = base64.urlsafe_b64encode(
            json.dumps(
                payload,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).decode("ascii").rstrip("=")

        return f"{encoded}.{self.signature(encoded)}"

    def read_session(self, token: str) -> str | None:
        if not isinstance(token, str) or len(token) > 2048:
            return None

        try:
            encoded, supplied_signature = token.split(".")

            if not hmac.compare_digest(
                supplied_signature,
                self.signature(encoded),
            ):
                return None

            padded = encoded + "=" * (-len(encoded) % 4)
            payload = json.loads(
                base64.urlsafe_b64decode(padded).decode("utf-8")
            )

            if not isinstance(payload, dict):
                return None

            if set(payload) != {"thread_id", "expires_at"}:
                return None

            if type(payload["expires_at"]) is not int:
                return None

            if payload["expires_at"] <= time.time():
                return None

            if not self.valid_thread_id(payload["thread_id"]):
                return None

            return payload["thread_id"]

        except (ValueError, TypeError, KeyError, UnicodeError):
            return None