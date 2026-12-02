# StateGraph Operations Assistant

John Nelson · AD331 Artificial Intelligence · Week 8 hands-on assignment

A Python 3.11+ LangGraph ReAct agent with thread-scoped short-term memory, SQLite checkpoints, a six-reasoning-turn bound, normalized SHA-256 repeat detection, and approval-gated simulations. FastAPI serves a responsive dashboard with chat, approval cards, tool contracts, a sticky checkpoint inspector, and an execution trace.

**Every tool uses classroom data. No real Kubernetes cluster or bank account is connected.** Metrics and balances remain fixed baseline snapshots; approved mutation tools return simulated results rather than modifying those snapshots.

## Quick start — Windows PowerShell

Inside your existing repository, preserve your `.env` and run:

```powershell
git pull --ff-only
uv sync --locked
uv run python -m scripts.setup_local
uv run pytest -v
```

`setup_local` fills only missing configuration values. It never prints secrets or replaces an existing API key or web secret. Keep `OPENAI_API_KEY` configured in `.env`; default `OPENAI_MODEL` is `gpt-4o-mini`. Copy the **APP_ACCESS_CODE** value privately from `.env` to unlock the web console. It is not your OpenAI key.

Start locally:

```powershell
uv run uvicorn src.app:app --host 127.0.0.1 --port 8008 --workers 1
```

Open **http://127.0.0.1:8008**. Ctrl+C stops this foreground server. For Docker, see [DOCKER.md](DOCKER.md).

## Modes and examples

| Mode | How to select | Behavior |
| --- | --- | --- |
| Live OpenAI | `APP_MODE=live` (default) | Your configured model selects tools; API charges can apply. |
| Offline rehearsal | `APP_MODE=demo` | Scripted example responses; no OpenAI calls. The same graph and approval controls run. Clearly labeled in the UI. |
| Repeat diagnostic | Check the dashboard toggle | A deterministic model repeats a deliberately failing metrics query. First attempt is recorded; the second is blocked. No OpenAI calls, even in live mode. |

Try **Safe metrics**, then **Memory** and follow up with `What is my name?` in the same conversation. **Scale cluster** and **Transfer** each pause before the simulated action. **Combined workflow** checks the 7.2% auth-service baseline, requests one approval for scaling, and a separate approval for the $1,500 transfer. Rejection cancels remaining queued work; it does not undo earlier completed simulations.

**New conversation** creates a fresh thread. The signed HttpOnly cookie associates a browser with its thread; arbitrary thread IDs and approval-state overrides are not accepted in API request bodies. Locking the console removes the browser cookie. Keep `SESSION_SECRET` stable if you need the same browser session after restarting the server. Signing-key rotation invalidates existing cookies.

## System architecture

```mermaid
flowchart TD
    S([START]) --> A[agent_node]
    A -->|prose approval handoff: bounded repair| A
    A -->|tool proposals| Q[select_tool_node]
    A -->|final response| E([END])
    Q --> C[circuit_breaker_node]
    C -->|safe| T[tool_executor_node]
    C -->|sensitive| P[prepare_approval_node]
    P --> H[human_approval_gate]
    H -->|interrupt: checkpoint and wait| W[Paused approval card]
    W -->|Command resume on same thread| H
    H -->|approved exact ticket| T
    H -->|rejected| R[abort_recovery]
    T -->|queued calls remain| Q
    T -->|queue empty| A
    A -->|six turns exhausted or model failure| F[error_node]
    C -->|repeat or invalid request| F
    Q -->|missing request| F
    P -->|invalid ticket preparation| F
    H -->|invalid decision| F
    T -->|unauthorized execution| F
    F --> E
    R --> E
```

Each graph transition is checkpointed. Database storage is managed for the application's lifetime in `src/checkpoint.py` and `src/app.py`. `src/service.py` serializes writes to each thread within **one application process**; deployment uses one worker and one instance. SQLite and in-process locks are not a distributed deployment design.

## State schema

`src/state.py` defines `AgentState(TypedDict)`:

| Fields | Purpose |
| --- | --- |
| `messages` with `add_messages` | Merge new messages into short-term conversation memory. |
| `run_id`, `iteration_count` | Identify the current user-request workflow; cap reasoning at six turns. |
| `executed_tool_hashes` | Last 12 attempted tool fingerprints, including failures. |
| `pending_tool_calls`, `current_tool_call` | Sequential tool-call queue and current request. |
| `pending_approval`, `approval_status` | Exact action ticket and operator decision. |
| `status`, `error_reason` | Ready/running/paused/completed/aborted/error outcome and diagnostics. |
| `trace`, `fault_injection` | Inspectable execution events and controlled failure demonstration. |
| `needs_tool_call` | Request one tool-required repair after an approval handoff in prose. |

A chat message asking for approval does not create a ticket. If the model makes that handoff without a function call, the graph checkpoints a repair flag and retries once with an explicit reminder and `tool_choice="required"`. That attempt counts toward the same six-turn budget; repeated failure stops with `MISSING_TOOL_PROPOSAL`. The retry only proposes a tool; it never bypasses validation or grants approval. Final answers return to ordinary tool choice after the proposal.

New user turns reset workflow counters and the queue; the message reducer preserves the conversation. Approval resumes use `Command(resume=...)` without resetting counters. Nodes return updates rather than mutating incoming state.

## Tool specification

| Tool | Contract | Classification |
| --- | --- | --- |
| `query_service_metrics` | `service_name`: auth-service or billing-service | Safe baseline query |
| `check_billing_balance` | `account_id`: ACCT-1001; baseline $25,000 | Safe baseline query |
| `scale_kubernetes_cluster` | Known service, integer replicas 1–20 | Sensitive infrastructure simulation |
| `execute_wire_transfer` | Vendor V-8812, finite numeric USD amount >0 and ≤10,000, cent precision | Sensitive financial simulation |

Booleans and numeric strings are rejected as transfer amounts. Unknown tools and extra arguments are rejected. `is_sensitive` comes from the server's registry, not model-supplied flags. The executor independently checks the ticket even after the approval gate.

## Interruption and resumption

1. The model proposes a tool call; selection, schema validation, and repeat checks run first.
2. A sensitive call enters `prepare_approval_node`, which creates the ticket. That returned state is saved before entering the gate.
3. `human_approval_gate` calls dynamic `interrupt()` outside a broad exception handler. No sensitive tool invocation occurs before the pause.
4. The browser displays the action, arguments, HIGH risk, ticket ID, and fingerprint. Refreshing the page reloads the pending checkpoint.
5. Approve/Reject submits only the ticket ID and decision. The service derives the thread from the signed cookie and validates the current ticket before resuming.
6. Approval permits only that action. Rejection routes directly to `abort_recovery`, without another model invocation. Invalid/stale submissions cannot change the pending action.
7. Terminal nodes close unanswered tool-call messages, clear pending work, and retain evidence and counters. A consumed ticket cannot be reused through the API.

The six-turn policy is checked **before** a model request. The separate LangGraph limit of 256 counts node transitions, providing a structural safety net for queued calls and approval nodes; it does not grant 256 model turns. Normalized JSON (`sort_keys=True`) is hashed with SHA-256. This is repeat detection, not external transaction idempotency. Real external integrations would need their own durable operation ledger and idempotent API contracts.

## Verification and deliverables

```powershell
uv run pytest -v
uv run python -m scripts.check_live_graph
```

Pytest uses fake models and temporary databases: **no OpenAI calls**. The separately invoked live check uses API credits. See [QA.md](QA.md) for coverage and verification limits, [ai_prompt_log.md](ai_prompt_log.md) for the genuine AI-code audit, [docs/RENDER.md](docs/RENDER.md) for deployment, and [docs/VIDEO_WALKTHROUGH.md](docs/VIDEO_WALKTHROUGH.md) for the timed script with exact Explorer paths and pointer cues.

Submit the completed [submission template](docs/SUBMISSION_TEMPLATE.md), the deployed URL or Docker demo note, and your 5–7 minute YouTube link. The assignment's supplied template labels differ from the course week; confirm the required Canvas heading before submitting.
