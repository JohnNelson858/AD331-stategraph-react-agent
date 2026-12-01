"""Check API routes using a fake model and temporary SQLite database."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from src.app import create_app


class FakeModel:
    async def ainvoke(self, messages):
        return AIMessage(content="Backend check completed.")


def main():
    with TemporaryDirectory() as directory:
        application = create_app(
            model=FakeModel(),
            database_path=Path(directory) / "checkpoints.db",
        )

        with TestClient(
            application,
            base_url="https://testserver",
        ) as client:
            health = client.get("/api/health")

            assert health.status_code == 200
            assert health.json()["checkpointer"] == "SQLite"
            print("PASS: Health endpoint reports the configured backend.")

            assert client.get("/api/state").status_code == 401
            assert client.post(
                "/api/run",
                json={"prompt": "Unauthorized request."},
            ).status_code == 401

            print("PASS: Conversation routes require authentication.")

            assert client.post(
                "/api/login",
                json={"access_code": "incorrect-code"},
            ).status_code == 401

            login = client.post(
                "/api/login",
                json={"access_code": os.environ["APP_ACCESS_CODE"]},
            )

            assert login.status_code == 200
            assert "httponly" in login.headers["set-cookie"].lower()

            first_thread = login.json()["thread_id"]
            first_cookies = dict(client.cookies)

            print("PASS: Valid login issues an HttpOnly session cookie.")

            tools = client.get("/api/tools").json()["tools"]

            assert len(tools) == 4
            assert sum(item["is_sensitive"] for item in tools) == 2
            assert client.get("/api/graph").status_code == 200

            print("PASS: Tool schemas and graph topology are available.")

            result = client.post(
                "/api/run",
                json={"prompt": "Check the backend."},
            )

            assert result.status_code == 200
            assert result.json()["state"]["status"] == "completed"

            print("PASS: Authenticated workflow completes through the API.")

            assert client.post(
                "/api/run",
                json={"prompt": "   "},
            ).status_code == 400

            assert client.post(
                "/api/run",
                json={
                    "prompt": "Attempt a thread override.",
                    "thread_id": "another-conversation",
                },
            ).status_code == 422

            print("PASS: Blank prompts and client thread overrides are rejected.")

            client.cookies.clear()

            second_login = client.post(
                "/api/login",
                json={"access_code": os.environ["APP_ACCESS_CODE"]},
            )

            second_thread = second_login.json()["thread_id"]
            second_state = client.get("/api/state").json()

            assert second_thread != first_thread
            assert second_state["state"]["messages"] == []

            client.cookies.clear()
            client.cookies.update(first_cookies)

            restored = client.get("/api/state").json()

            assert restored["thread_id"] == first_thread
            assert restored["state"]["status"] == "completed"

            print("PASS: Browser sessions retain separate conversations.")

    print("Web API checks passed. No OpenAI requests were made.")


if __name__ == "__main__":
    main()