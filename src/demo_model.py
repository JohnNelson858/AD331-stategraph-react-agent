"""Deterministic rehearsal models. These never call an LLM provider."""

import json
import re
from uuid import uuid4

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage


def tool_call(name, arguments):
    return AIMessage(content="", tool_calls=[{
        "id": f"call_{uuid4().hex}", "name": name,
        "args": arguments, "type": "tool_call",
    }])


class RepeatingMetricsModel:
    """Always propose the same query to exercise the real repeat detector."""

    async def ainvoke(self, messages):
        return tool_call("query_service_metrics", {"service_name": "auth-service"})


class RehearsalModel:
    """Script the supplied UI examples for offline testing and rehearsal only."""

    async def ainvoke(self, messages):
        user_index = max(i for i, m in enumerate(messages) if isinstance(m, HumanMessage))
        prompt = str(messages[user_index].content)
        lower = prompt.lower()
        observations = {
            m.name: json.loads(m.content)
            for m in messages[user_index + 1:] if isinstance(m, ToolMessage)
        }
        if "name" in lower:
            names = [re.search(r"my name is\s+([A-Za-z][A-Za-z '-]{0,50})", str(m.content), re.I)
                     for m in messages if isinstance(m, HumanMessage)]
            names = [m.group(1).strip().rstrip(".") for m in names if m]
            return AIMessage(content=f"Your name is {names[-1]}." if names else "I do not have your name in this conversation.")

        wants_scale = "scale" in lower or "replica" in lower and "to " in lower
        wants_transfer = "transfer" in lower or "wire" in lower
        service = "billing-service" if "billing-service" in lower else "auth-service"
        needs_metrics = wants_scale or any(word in lower for word in ("metric", "error rate", "auth-service"))
        if needs_metrics and "query_service_metrics" not in observations:
            return tool_call("query_service_metrics", {"service_name": service})
        if "balance" in lower and "check_billing_balance" not in observations:
            return tool_call("check_billing_balance", {"account_id": "ACCT-1001"})
        metrics = observations.get("query_service_metrics", {})
        if metrics and not metrics.get("ok"):
            return AIMessage(content="The simulated metrics query failed. I cannot justify a change from missing evidence.")
        if "over 5" in lower and metrics.get("error_rate_percent", 0) <= 5:
            return AIMessage(content="The classroom baseline does not exceed 5%; no sensitive action was proposed.")
        if wants_scale and "scale_kubernetes_cluster" not in observations:
            match = re.search(r"(?:replicas?\s+to|scale\s+(?:it\s+)?to)\s*(\d+)", lower)
            return tool_call("scale_kubernetes_cluster", {"service_name": service, "replica_count": int(match.group(1)) if match else 10})
        if wants_transfer and "execute_wire_transfer" not in observations:
            match = re.search(r"\$\s*([\d,]+(?:\.\d{1,2})?)", lower)
            return tool_call("execute_wire_transfer", {"recipient_id": "V-8812", "amount_usd": float(match.group(1).replace(",", "")) if match else 1500.0})

        lines = []
        if metrics:
            lines.append(f"The simulated {service} baseline error rate is {metrics['error_rate_percent']}%, with {metrics['replica_count']} replicas.")
        if "check_billing_balance" in observations:
            lines.append("The classroom baseline balance for ACCT-1001 is $25,000.00.")
        if "scale_kubernetes_cluster" in observations:
            count = observations["scale_kubernetes_cluster"]["requested_replica_count"]
            lines.append(f"Approved scaling to {count} replicas was simulated. No real cluster changed.")
        if "execute_wire_transfer" in observations:
            amount = observations["execute_wire_transfer"]["amount_usd"]
            lines.append(f"An approved transfer of ${float(amount):,.2f} to V-8812 was simulated. No money moved.")
        return AIMessage(content="\n\n".join(lines) or "Offline rehearsal is ready. Use an example prompt, or switch APP_MODE to live for OpenAI responses.")
