"""Check approval binding without executing tools or calling OpenAI."""

from copy import deepcopy

from src.approval import (
    create_approval_ticket,
    validate_approval_decision,
)


def expect_rejection(ticket, request, response) -> None:
    try:
        validate_approval_decision(ticket, request, response)
    except ValueError:
        return

    raise AssertionError("An invalid approval was accepted.")


def main() -> None:
    request = {
        "id": "call_approval_check",
        "name": "execute_wire_transfer",
        "args": {
            "recipient_id": "V-8812",
            "amount_usd": 1500,
        },
    }

    ticket = create_approval_ticket(request)

    approval = {
        "ticket_id": ticket["ticket_id"],
        "decision": "APPROVED",
    }

    assert validate_approval_decision(
        ticket, request, approval
    ) == "APPROVED"

    print("PASS: Approval matches the exact requested action.")

    rejection = {
        "ticket_id": ticket["ticket_id"],
        "decision": "REJECTED",
    }

    assert validate_approval_decision(
        ticket, request, rejection
    ) == "REJECTED"

    print("PASS: Rejection is recognized explicitly.")

    changed_request = deepcopy(request)
    changed_request["args"]["amount_usd"] = 9000

    expect_rejection(ticket, changed_request, approval)
    print("PASS: Changed financial arguments invalidate approval.")

    stale = {
        "ticket_id": "an-old-ticket",
        "decision": "APPROVED",
    }

    expect_rejection(ticket, request, stale)
    print("PASS: Stale approval tickets are rejected.")

    print("Approval contract checks passed. No actions were executed.")


if __name__ == "__main__":
    main()