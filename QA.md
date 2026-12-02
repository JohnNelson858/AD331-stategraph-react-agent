# QA verification

## Repository completion checks — December 1, 2026

| Check | Result |
| --- | --- |
| `uv sync --locked` | Passed with the committed lockfile, Python 3.11.18 in the authoring environment. John's earlier environment used Python 3.11.17. |
| `uv run pytest -v` | **59 passed**. No real API keys or live model requests are used by these tests. |
| `node --check src/static/app.js` | Passed. Node is only a development syntax-check tool; the app has no Node runtime requirement. |
| `git diff --check` | Passed. |
| Real Chromium browser flow | Passed login, metrics, memory, scale approval, page-refresh/resume, transfer rejection, repeat diagnostic, and the combined two-ticket workflow. |
| Responsive browser layout | Reviewed at 1440×1000 and 390×844; no horizontal mobile overflow. No JavaScript page exceptions in the walkthrough. |
| Existing user live check | John reported successful live OpenAI metrics (7.2%, three replicas), same-thread name recall, and SQLite save before repository completion. The assistant did not repeat paid calls. |
| Docker image build/runtime | John verified the original image built and started, health returned live/LangGraph/SQLite, and the metrics prompt returned 7.2% and three replicas. The approval-handoff repair needs a local image rebuild. Docker CLI/daemon remains unavailable in the authoring environment. |
| Render deployment | Prepared and documented; actual service deployment and its URL remain to be verified. |

## Live approval-handoff regression

John’s live model returned prose asking for approval while the UI marked the text-only turn Completed. Neither action had executed, and no approval card existed. The offline example model had emitted correct calls, so the earlier suite did not catch this live response pattern.

`tests/test_tool_handoff.py` adds ten cases: both screenshot patterns with approval and rejection; a repeated no-call response; six-turn-budget preservation; three informational/final-answer non-regressions; and the actual OpenAI SDK request payload through HTTPX MockTransport. The payload test verifies `tool_choice="required"`, all four schemas, and sequential calling without making a network request. A user live retest is still needed after rebuilding.

## Automated coverage

- **Graph flow:** safe autonomous traversal, matching observations, message-reducer memory, session isolation, and returned updates without input mutation.
- **Cycle protection:** turns 1–6 allowed, a seventh request blocked, sorted JSON fingerprints, numeric normalization, alternating repeats, failed attempts retained, and a six-turn limit across six distinct approved actions.
- **HITL:** pause before sensitive execution, SQLite close/reopen/resume with the same ticket, exact-argument binding, stale-ticket refusal, executor defense in depth, rejection without another model call, and separate approvals for scaling and transfer.
- **HTTP service:** protected routes, HttpOnly/SameSite cookies, browser conversation separation, pending-approval refresh, double submission, new conversation, tool schemas, graph topology, client state overrides, cross-origin writes, and logout.
- **Security regressions:** boolean/string monetary coercion, invalid/nonfinite amounts, unknown tools, extra arguments, malformed/tampered/expired cookies, concurrent requests, and stale decisions.
- **Packaging/setup:** actual dashboard assets served from a fresh checkout, and setup preserves existing API/access/signing values without printing them.

The deterministic model is a test fixture and a clearly labeled rehearsal option. It proves orchestration and state behavior; it is not evidence of LLM reasoning quality. The live check is opt-in:

```powershell
uv run python -m scripts.check_live_graph
```

That command uses OpenAI credits. The repeat-call toggle does not: it uses a deterministic repeating model, an injected failure, and the application's actual graph, hashing, and error path.

## Complete local container verification

```powershell
docker compose up --build -d
docker compose ps
Invoke-RestMethod http://127.0.0.1:8008/api/health
```

Then verify a safe prompt, a same-thread follow-up, Approve, Reject, and the repeat diagnostic. Optionally pause at a ticket, restart the container, and refresh in the same browser before deciding. The named volume and unchanged signing secret are required for that recovery. These runtime/container results must be checked before claiming them in the recording.

## Scope of guarantees

Per-thread locks assume one process/worker and one instance. Tool actions are simulations, not real distributed financial or infrastructure transactions. SHA-256 fingerprints detect recent repeated attempts; they do not supply external exactly-once semantics. SQLite persists only while the database file is retained. Free Render local storage does not retain it across restarts, redeploys, or spin-down. The local Compose named volume is the simple persistence demonstration.
