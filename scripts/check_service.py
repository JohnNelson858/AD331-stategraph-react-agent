"""Verify request coordination without OpenAI or real actions."""

import asyncio

from langchain_core.messages import AIMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver

from src.graph import build_graph
from src.service import AgentService, WorkflowConflict


class TransferModel:
    async def ainvoke(self, messages):
        if isinstance(messages[-1], ToolMessage):
            return AIMessage(content="Simulation completed.")

        return AIMessage(
            content="",
            tool_calls=[
                {
                    "id": "call_service_transfer",
                    "name": "execute_wire_transfer",
                    "args": {
                        "recipient_id": "V-8812",
                        "amount_usd": 1500,
                    },
                    "type": "tool_call",
                }
            ],
        )


class SlowModel:
    def __init__(self):
        self.entered = asyncio.Event()
        self.release = asyncio.Event()

    async def ainvoke(self, messages):
        self.entered.set()
        await self.release.wait()
        return AIMessage(content="Finished.")


async def expect_conflict(operation):
    try:
        await operation
    except WorkflowConflict:
        return

    raise AssertionError("A conflicting request was accepted.")


async def main():
    service = AgentService(
        build_graph(TransferModel(), InMemorySaver())
    )
    thread_id = service.new_thread_id()

    await service.run_turn(
        thread_id,
        "Transfer $1,500 to V-8812.",
    )

    snapshot = await service.snapshot(thread_id)
    ticket_id = snapshot.values["pending_approval"]["ticket_id"]

    await expect_conflict(
        service.run_turn(thread_id, "Start another request.")
    )

    print("PASS: New prompts are blocked while approval is pending.")

    try:
        await service.resume(thread_id, "stale-ticket", "APPROVED")
    except ValueError:
        pass
    else:
        raise AssertionError("A stale approval was accepted.")

    snapshot = await service.snapshot(thread_id)

    assert snapshot.next == ("human_approval_gate",)
    assert snapshot.values["pending_approval"]["ticket_id"] == ticket_id

    print("PASS: Stale approval leaves the valid pending ticket intact.")

    rejected = await service.resume(
        thread_id,
        ticket_id,
        "REJECTED",
    )

    assert rejected["status"] == "aborted"
    assert rejected["executed_tool_hashes"] == []

    await expect_conflict(
        service.resume(thread_id, ticket_id, "APPROVED")
    )

    print("PASS: A resolved approval cannot be submitted again.")

    model = SlowModel()
    concurrent_service = AgentService(
        build_graph(model, InMemorySaver())
    )
    concurrent_thread = concurrent_service.new_thread_id()

    task = asyncio.create_task(
        concurrent_service.run_turn(concurrent_thread, "First request.")
    )

    try:
        await asyncio.wait_for(model.entered.wait(), timeout=5)

        await expect_conflict(
            concurrent_service.run_turn(
                concurrent_thread,
                "Overlapping request.",
            )
        )
    finally:
        model.release.set()
        await task

    print("PASS: Overlapping conversation requests are rejected.")
    print("Service checks passed. No OpenAI requests or real actions occurred.")


if __name__ == "__main__":
    asyncio.run(main())