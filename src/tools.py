"""Classroom tools: two read-only queries and two simulated actions."""

from decimal import Decimal
from typing import Annotated, Literal

from langchain_core.tools import tool
from pydantic import Field


ServiceName = Literal["auth-service", "billing-service"]
AccountId = Literal["ACCT-1001"]
VendorId = Literal["V-8812"]

ReplicaCount = Annotated[
    int,
    Field(strict=True, ge=1, le=20),
]

TransferAmount = Annotated[
    float,
    Field(
        strict=True,
        gt=0,
        le=10_000,
        multiple_of=0.01,
        allow_inf_nan=False,
    ),
]


@tool
def query_service_metrics(service_name: ServiceName) -> dict:
    """Read simulated service metrics, including error rate and replicas."""
    metrics = {
        "auth-service": {
            "error_rate_percent": 7.2,
            "replica_count": 3,
        },
        "billing-service": {
            "error_rate_percent": 1.1,
            "replica_count": 2,
        },
    }

    return {
        "ok": True,
        "simulated": True,
        "service_name": service_name,
        "snapshot": "Classroom baseline metrics",
        **metrics[service_name],
    }


@tool
def check_billing_balance(account_id: AccountId) -> dict:
    """Read the simulated billing balance for account ACCT-1001."""
    return {
        "ok": True,
        "simulated": True,
        "account_id": account_id,
        "available_balance_usd": "25000.00",
        "currency": "USD",
        "snapshot": "Classroom baseline balance",
    }


@tool
def scale_kubernetes_cluster(
    service_name: ServiceName,
    replica_count: ReplicaCount,
) -> dict:
    """Propose a simulated replica change by emitting this function call.

    Call this when the operator requests scaling. The graph intercepts the
    proposal and displays an approval card BEFORE invoking the function body.
    Do not ask for permission in chat instead of emitting the function call.
    The returned result describes an approved simulation, never a real change.
    """
    return {
        "ok": True,
        "simulated": True,
        "action": "scale_kubernetes_cluster",
        "service_name": service_name,
        "requested_replica_count": replica_count,
        "status": "simulated_completed",
        "message": (
            "Scaling simulation completed. "
            "No real Kubernetes cluster was changed."
        ),
    }


@tool
def execute_wire_transfer(
    recipient_id: VendorId,
    amount_usd: TransferAmount,
) -> dict:
    """Propose a simulated USD transfer by emitting this function call.

    Call this when the operator requests a transfer. The graph intercepts the
    proposal and displays an approval card BEFORE invoking the function body.
    Do not ask for permission in chat instead of emitting the function call.
    The returned result describes an approved simulation; no money moves.
    """
    amount = Decimal(str(amount_usd)).quantize(Decimal("0.01"))

    return {
        "ok": True,
        "simulated": True,
        "action": "execute_wire_transfer",
        "recipient_id": recipient_id,
        "amount_usd": format(amount, ".2f"),
        "currency": "USD",
        "status": "simulated_completed",
        "message": (
            "Transfer simulation completed. "
            "No money was moved or deducted."
        ),
    }


TOOLS = [
    query_service_metrics,
    check_billing_balance,
    scale_kubernetes_cluster,
    execute_wire_transfer,
]

TOOL_REGISTRY = {item.name: item for item in TOOLS}

# Trusted application metadata, not a decision supplied by the model.
for item in TOOLS:
    sensitive = item.name in {
        "scale_kubernetes_cluster",
        "execute_wire_transfer",
    }

    item.metadata = {
        "is_sensitive": sensitive,
        "risk": "HIGH" if sensitive else "LOW",
    }
