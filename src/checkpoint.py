"""Manage the SQLite connection used for graph checkpoints."""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver


PROJECT_ROOT = Path(__file__).resolve().parents[1]


@asynccontextmanager
async def open_checkpointer(
    database_path: str | Path | None = None,
) -> AsyncIterator[AsyncSqliteSaver]:
    """Keep checkpoint storage open for the caller's entire context."""
    load_dotenv(PROJECT_ROOT / ".env")

    configured_path = (
        database_path
        if database_path is not None
        else os.getenv("CHECKPOINT_DB", "data/checkpoints.db")
    )

    path = Path(configured_path).expanduser()

    if not path.is_absolute():
        path = PROJECT_ROOT / path

    path.parent.mkdir(parents=True, exist_ok=True)

    async with AsyncSqliteSaver.from_conn_string(str(path)) as saver:
        yield saver