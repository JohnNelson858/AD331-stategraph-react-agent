# Video walkthrough — target 6:40, hard stop before 7:00

John Nelson · AD331 · State-Graph ReAct Agent

## Before recording

- Run `git pull --ff-only`, `uv sync --locked`, `uv run python -m scripts.setup_local`, and `uv run pytest -v`.
- Verify `docker compose up --build -d`, then open http://127.0.0.1:8008. Keep `APP_MODE=live` for the live-model demonstration. If using the verified Render service instead, warm it before starting the timer.
- Unlock privately with APP_ACCESS_CODE. Close `.env` before recording. Never display the API key, application access code, signing secret, or cookies.
- Reserve a strip beside your screen capture for the webcam so your face stays visible without covering code, approval buttons, or the inspector. Use readable editor zoom and a browser window around 1280–1440 pixels wide.
- In VS Code, press **Ctrl+P** to pre-open these exact relative paths: `src/state.py`, `src/graph.py`, `ai_prompt_log.md`, `src/tools.py`, `src/approval_nodes.py`, `src/circuit_breaker.py`, and `Dockerfile`.
- Have the terminal ready at the repository root. The visible PowerShell prompt should end in `AD331-stategraph-react-agent>`.
- Prepare the prompts below in a private note. Rehearse with a stopwatch; timestamps include pointer movements and short response waits. Do not read the cue text aloud. If your natural delivery is slower, shorten narration rather than exceeding 7:00.

## 0:00–0:55 — Architecture and state

**Show / point:** VS Code Explorer → expand **src** → open **state.py**. Ctrl+F `class AgentState`. Point to `messages`, `iteration_count`, `executed_tool_hashes`, and `pending_approval`. Ctrl+P `src/graph.py`; find `def build_graph`, then scroll to the conditional edges. Do not read every import or edge aloud.

**Say:**

> Hello, I’m John Nelson. This is my state-graph ReAct operations assistant. The model proposes actions, while application code controls execution, memory, and permission.
>
> In src, state.py defines the shared typed state. Messages use a reducer to preserve conversation history. The iteration counter and tool fingerprints belong to the current workflow. Pending approval records the exact action waiting for a human decision.
>
> In graph.py, the model node feeds a tool-selection and circuit-breaker path. Safe calls reach the executor. Sensitive calls pause at human approval. Approval resumes execution; rejection ends through recovery. SQLite checkpoints retain thread state while the database file persists. Each browser receives its own signed conversation session.

## 0:55–2:15 — AI generation and two genuine audit findings

**Show / point:** Ctrl+P `ai_prompt_log.md`. Point to **Initial request and generation provenance**, the baseline commit link, **Audit 1**, and its reproduction/diff. Ctrl+P `src/tools.py`, Ctrl+F `TransferAmount`; point directly to `strict=True`. Return to the audit log’s **Audit 3**. Open `src/agent_node.py`, find `needs_repair`, then find `tool_choice="required"`. Briefly open `tests/test_security.py` and find `test_invalid_transfer_arguments_rejected`.

**Say:**

> This audit log records the actual initial request and links the original AI-generated backend commit. I inspected that version rather than inventing intentionally unsafe examples.
>
> The first concrete flaw was numeric coercion. The original transfer schema accepted the boolean true and converted it into one dollar. Range checks alone did not reject it. I added strict numeric validation here, while preserving valid integer and decimal amounts. The regression tests reject booleans, numeric strings, nonfinite numbers, and fractional cents. The approval gate cannot replace a correct argument contract.
>
> The second flaw appeared with the live model: it asked for approval in chat without proposing a function call, and the interface marked that response completed. I clarified the tool descriptions and added one bounded, tool-required repair cycle. The proposal still passes the real approval gate, and the retry consumes the same reasoning budget.
>
> I also audited state mutation, rejection loops, normalized hashes, checkpoint lifetime, session isolation, and concurrent submissions. Those controls are documented and tested; I did not claim every possible defect existed in the draft.

## 2:15–3:10 — Live safe execution and memory

**Show / point:** Switch to the dashboard. Point to **LIVE OPENAI · SIMULATED TOOLS**. Click **Safe metrics**, then **Run workflow**. Point to the response's 7.2% and three replicas. Expand an **Execute tool** event to show arguments/result. Click **Memory**, run it, then replace the prompt with `What is my name?` and run again. Point to the unchanged thread ID and name recall.

**Say:**

> This dashboard is using the live configured model, with simulated operations data. I’ll start with a read-only query. The model selects query_service_metrics, supplies structured arguments, and receives the baseline observation. The answer reports seven point two percent errors and three replicas, without an approval interruption.
>
> The execution trace exposes the node order, tool arguments, and returned evidence. The sticky inspector shows the checkpoint and reasoning count as the workflow progresses.
>
> Next, I tell the assistant my name and ask it to recall that name in the same thread. The conversation messages are retained, while each new user request gets fresh workflow counters. A new conversation would have separate memory.

## 3:10–4:40 — Human approval and rejection

**Show / point:** Click **Scale cluster** and run. Point to the approval card's tool name, replica count, HIGH risk, and ticket/fingerprint. Point to inspector **PAUSED · human_approval_gate**. Refresh the page to show the same pending ticket, then click **Approve action**. Show the completed scaling simulation in the trace. Next click **Transfer** and run; point to **$1,500.00** and **V-8812**, then click **Reject action**. Show **Rejected**, `abort_recovery`, and no transfer execution event.

**Say:**

> Scaling is classified as sensitive by the server’s tool registry. The graph prepares a ticket, checkpoints it, and interrupts before the executor. The card shows the requested service and replica count. This pending action has not run.
>
> The ticket binds approval to the tool-call ID, normalized arguments, and fingerprint. Refreshing reloads the pending checkpoint instead of creating a different action. I approve this ticket. The graph resumes on the same thread, validates authorization again, and completes the scaling simulation. No real Kubernetes cluster changes.
>
> Now I’ll request a financial action and reject it. The card identifies the vendor and fifteen-hundred-dollar amount. Rejection routes directly to abort recovery, without another model call that could ask for approval again. The trace confirms that the transfer did not execute. Earlier completed simulations are retained rather than described as automatically rolled back.
>
> In the combined example, scaling and transfer require separate tickets. Approving one action does not grant blanket permission for the next.

## 4:40–5:40 — Circuit breaker and cycle bounding

**Show / point:** Check **Repeat-call diagnostic**, then run. Point to the explicit **NO OPENAI** mode label, `DUPLICATE_TOOL_CALL`, **2 / 6** reasoning turns, and **1** tool attempt. Expand the failing executor event and subsequent breaker/error events. Briefly show `src/circuit_breaker.py`: Ctrl+F `sort_keys=True`, then `recent`, then `iteration_count >= MAX_ITERATIONS`.

**Say:**

> This toggle is a deterministic diagnostic, clearly labeled as making no OpenAI requests. It deliberately repeats the same failing metrics proposal so the real graph’s protection can be demonstrated reliably.
>
> The first attempt returns an injected error and records its fingerprint. On the second proposal, the circuit breaker sees the repeated tool name and normalized arguments and stops before another execution. That is why we see two reasoning turns but only one tool attempt.
>
> The code sorts JSON keys before hashing and checks a sliding window, so argument-key order and alternating repeats cannot evade this recent-call policy. A separate pre-call check limits reasoning to six turns, including across approval pauses. The node-transition safety limit is separate from the six-model-turn rule.

## 5:40–6:15 — Automated QA

**Show / point:** Switch to the PowerShell terminal in the repository. Run:

```powershell
uv run pytest -v
```

Point to graph flow/memory tests, HITL approval/rejection tests, the distinct-call six-turn test, security regressions, and the final passing count. The suite does not call OpenAI. Do not read every parameterized test name.

**Say:**

> The automated suite covers autonomous traversal, same-thread memory, separate sessions, exact approval, rejection without a re-prompt loop, duplicate detection, and the independent six-turn bound. It also reopens SQLite to resume a pending approval and checks concurrent requests and consumed tickets.
>
> All of these tests use controlled models and temporary databases. They do not spend OpenAI credits. The live model and memory were demonstrated separately in the dashboard.

## 6:15–6:40 — Packaging and close

**Show / point:** Ctrl+P `Dockerfile`; point to locked dependencies, non-root user, PORT handling, and single-worker CMD. Optionally show `docker compose ps` if already ready; avoid starting another build during the recording.

**Say:**

> The application is packaged for Docker and Render with locked dependencies and one worker. Local Compose retains SQLite in a named volume. Free Render storage is ephemeral, so I distinguish active-instance memory from restart persistence.
>
> The result is a working agent whose decisions remain inspectable and whose sensitive actions require explicit, scoped human approval. Thank you.

## After recording

Verify actual duration is **at least 6:00 and no more than 7:00**; aim near 6:40. Check the webcam is visible throughout and no secrets appear. Upload as Unlisted or Public to YouTube. Complete `docs/SUBMISSION_TEMPLATE.md` with the actual URL and duration. Do not report a deployment, container build, or test result you have not personally verified.
