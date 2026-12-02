# AI prompt and audit log

John Nelson · AD331 State-Graph ReAct Agent

## Initial request and generation provenance

The actual initial request supplied to ChatGPT began:

> Help me with assignment. I have created https://github.com/JohnNelson858/AD331-stategraph-react-agent in GitHub. Let’s build a Docker container with the intention of publishing on my Render service. Return a narrative for the video presentation to follow with queues to point at. Let’s try to keep it about 7 minutes but it can go over if it must. We will proceed one step at a time and wait for me to tell you to proceed to the next step. Ask any questions necessary.

The request included the complete assignment: Python 3.11+, LangGraph typed state, safe versus sensitive tools, SQLite or memory checkpointing, a six-turn bound, normalized SHA-256 repeat detection, dynamic interruption, interactive web UI, automated tests, Docker/Render, and a 5–7 minute recording. The stricter assignment timing takes precedence over going over seven minutes.

ChatGPT generated the backend incrementally through conversation. John ran each provided check, including the live OpenAI safe-tool and memory checks, and reported their outputs. The resulting original generated baseline is preserved in commit [`5455fb13394420ab977bbeeef2652b19837039f2`](https://github.com/JohnNelson858/AD331-stategraph-react-agent/commit/5455fb13394420ab977bbeeef2652b19837039f2). That is the auditable draft, not an invented intentionally vulnerable example.

After the workflow changed to repository-based editing, the assistant cloned that exact commit, reproduced the following two defects, fixed them, and added automated regressions. No real API key or signing secret was transferred into the repository.

## Audit 1 — Boolean accepted as a financial amount

**Location:** `src/tools.py`, `TransferAmount`.

The original float field constrained range and cents but allowed type coercion. Reproduction against the original source:

```python
normalize_arguments("execute_wire_transfer", {
    "recipient_id": "V-8812", "amount_usd": True
})
# {'recipient_id': 'V-8812', 'amount_usd': 1.0}
```

An accidental boolean became a valid one-dollar request. An approval gate does not correct an ambiguous argument contract.

```diff
 TransferAmount = Annotated[
     float,
     Field(
+        strict=True,
         gt=0,
         le=10_000,
         multiple_of=0.01,
         allow_inf_nan=False,
     ),
 ]
```

**Verification:** `tests/test_security.py::test_invalid_transfer_arguments_rejected` includes `True`, `False`, numeric strings, zero, negative values, nonfinite values, and fractional cents. Integer `1500` and float `1500.0` remain accepted and normalize to the same fingerprint. All financial actions remain simulated.

## Audit 2 — Fresh checkout could not import the web app

**Location:** original `src/app.py` static mount and missing `src/static` assets.

The local setup created an empty directory, so John's local API checks passed. Git does not track empty directories. Cloning the published baseline and importing `src.app` produced:

```text
RuntimeError: Directory '.../src/static' does not exist
```

This prevented starting the app or container on another machine. Hiding the error with `check_dir=False` would not provide the missing interface.

```diff
 # Repository tree, before
 src/app.py
-# src/static was an untracked empty local directory
+src/static/index.html
+src/static/style.css
+src/static/app.js
```

The final repository includes the actual dashboard assets, and the Dockerfile explicitly copies `src`. The static mount now points to shipped files.

**Verification:** `tests/test_web_api.py::test_dashboard_and_static_assets_exist_in_fresh_checkout` requests the root page, stylesheet, and JavaScript and checks HTTP 200. Syntax checking and browser review are separately described in `QA.md`.

## Audit 3 — Live model asked for chat approval without a function call

**Locations:** `src/tools.py`, `src/model.py`, `src/agent_node.py`, `src/graph.py`, and `src/state.py`.

John’s live scaling and transfer screenshots showed Completed responses containing “Please provide the necessary approval to proceed” but no approval card. The live model was describing a future proposal instead of emitting it. Tool descriptions said approval was required before invocation, which confused model proposal with application execution. The agent node also treated every valid text-only response as completed.

```diff
-"""Simulate a USD transfer. Requires human approval before invocation."""
+"""Propose a simulated USD transfer by emitting this function call.
+The graph intercepts the proposal and displays an approval card
+BEFORE invoking the function body."""

-"status": "running" if requests else "completed"
+"status": "running" if requests or needs_repair else "completed"
+"needs_tool_call": needs_repair
```

The system instruction now explicitly separates emitting a proposal from executing the tool body. A recognized chat-approval handoff triggers one checkpointed repair cycle. The retry adds a reminder and overrides tool choice to `required` only for that attempt. It counts toward the same six-turn bound. A repeated text-only response ends with `MISSING_TOOL_PROPOSAL`; an actual proposal still passes the existing normalizer, repeat detector, exact approval gate, and independent executor authorization. This reliability heuristic is not an authorization decision or a general natural-language intent parser.

**Verification:** ten new tests reproduce the screenshot patterns through HTTP for both tools and both decisions, assert zero executions before approval, check bounded failure and the six-turn boundary, retain ordinary informational answers, and inspect the actual SDK payload with a mock HTTP transport. No real OpenAI call was made during this repair. The user must pull, rebuild, and retest in live mode. The prior 49-test suite used correct scripted tool proposals and therefore missed this particular live-model behavior.

## State/checkpoint audit — inspected and retained controls

| Concern from assignment | Finding and verification |
| --- | --- |
| In-place state mutation | Nodes return update dictionaries; input-state comparisons verify the existing implementation. No such bug was falsely attributed to the draft. |
| Rejection approval loop | Gate routes to `abort_recovery`, not back to the model. Full-graph test verifies model-call count stays at one and no sensitive invocation occurs. |
| Unnormalized hashing | Existing code validates schemas, sorts JSON keys, and checks a sliding window. Key-order, integer/float equivalence, and A→B→A tests retained. |
| Counter reset after approval | `Command(resume=...)` uses the same persisted state. Six distinct approved requests still stop at six reasoning turns. |
| Checkpointer connection lifetime | Connection context wraps the app lifetime; reopening the SQLite file restores a pending ticket. |
| Thread/session pollution | Random per-browser IDs are bound by signed HttpOnly cookies. Request bodies cannot override thread or approval state. Separate-session HTTP tests cover isolation. |
| Checkpoint race/double click | Per-thread async locks reject overlapping changes; stale/consumed tickets are rejected. This is explicitly a single-worker, single-instance design. |

## Additional final changes

- Added an offline rehearsal model and a separately labeled deterministic repeat-failure diagnostic; neither is represented as live LLM reasoning.
- Added read-only checkpoint inspection, schema drawers, approval refresh/resume, safe text rendering, and cross-origin write rejection.
- Added runtime packaging, tests, setup helper, documentation, and a timed video script.
- Removed a UTF-8 BOM from the template/ignore files as normalization only. The installed Git and dotenv versions tolerated it, so it is **not counted as a reproduced bug**.
- Documented that free Render storage is ephemeral, while a local Docker named volume retains SQLite. No external exactly-once transaction guarantee is claimed.

## Verification record

See `QA.md` for the final test count, commands, browser-check outcome, and the Docker verification boundary. The assistant did not make live OpenAI calls during repository completion. John's earlier reported live check successfully returned auth-service baseline 7.2%, three replicas, and same-thread name recall.
