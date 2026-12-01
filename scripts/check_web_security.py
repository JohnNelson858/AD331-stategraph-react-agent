"""Check web security without displaying secrets or calling OpenAI."""

import os
from unittest.mock import patch
from uuid import uuid4

from src.web_security import WebSecurity


def main():
    security = WebSecurity()

    assert security.valid_access_code(os.environ["APP_ACCESS_CODE"])
    assert not security.valid_access_code("incorrect-access-code")

    print("PASS: Correct access code accepted; incorrect code rejected.")

    thread_id = uuid4().hex
    token = security.issue_session(thread_id)

    assert security.read_session(token) == thread_id

    print("PASS: Signed session identifies its conversation.")

    replacement = "0" if token[-1] != "0" else "1"
    tampered = token[:-1] + replacement

    assert security.read_session(tampered) is None

    print("PASS: Modified session cookies are rejected.")

    with patch("src.web_security.time.time", return_value=0):
        expired = security.issue_session(thread_id)

    assert security.read_session(expired) is None

    print("PASS: Expired session cookies are rejected.")
    print("Web security checks passed. No secrets were displayed.")


if __name__ == "__main__":
    main()