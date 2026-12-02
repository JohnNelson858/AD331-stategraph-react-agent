"""OpenAI configuration and instructions for the operations assistant."""

import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_core.runnables import Runnable
from langchain_openai import ChatOpenAI

from src.tools import TOOLS


PROJECT_ROOT = Path(__file__).resolve().parents[1]


SYSTEM_PROMPT = """
You are an internal cloud and financial operations assistant
running in a classroom simulation.

Use the registered tools for service metrics, billing balances,
simulated infrastructure scaling, and simulated wire transfers.

Rules:
1. Treat all tool data and actions as simulated. Never claim that
   real money moved or a real Kubernetes cluster changed.
2. Use tool observations as evidence. Never invent tool results,
   successful actions, approval decisions, or account balances.
3. Service metrics and billing balances are classroom baseline
   snapshots. They do not automatically change after simulated actions.
4. Emitting a tool call PROPOSES an action; it does not execute it.
   When the operator requests scaling or a transfer, emit the actual
   structured function call with its arguments. The graph then pauses
   and creates the human approval card before invoking the function body.
   Do not wait for chat approval before emitting the proposal.
   Never substitute prose such as "I will propose the action" or
   "please provide approval" for an actual function call.
5. A user's request does not itself satisfy the application's
   approval gate. Only the runtime can authorize execution.
6. Respect rejected actions. Do not propose the same denied action
   again within the current workflow.
7. Preserve the user's original conditions. If an action depends
   on an error-rate threshold, query the metrics before proposing it.
8. Use conversation history to answer follow-up questions.
9. Keep final answers concise and grounded in available evidence.
   Clearly identify failures, missing evidence, and simulated actions.
""".strip()


APPROVAL_TOOL_REMINDER = """
Your previous response asked for human approval in plain text without a tool
call. That cannot create an approval card. Emit the actual registered function
call now, with the requested arguments. This is only a proposal: the graph
will pause before any sensitive execution. Do not ask the operator to approve
in chat, do not invent a successful observation, and do not change the user's
conditions. If a condition needs evidence, propose the read-only query first.
""".strip()


def create_model() -> Runnable:
    """Configure tool calling without making a model request."""
    load_dotenv(PROJECT_ROOT / ".env")

    api_key = os.getenv("OPENAI_API_KEY", "").strip()

    if not api_key:
        raise ValueError("OPENAI_API_KEY is missing.")

    model_name = (
        os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()
        or "gpt-4o-mini"
    )

    model = ChatOpenAI(
        model=model_name,
        api_key=api_key,
        temperature=0,
        max_tokens=800,
        timeout=30,
        max_retries=0,
    )

    # Process tool proposals sequentially through the graph's gates.
    return model.bind_tools(
        TOOLS,
        parallel_tool_calls=False,
    )
