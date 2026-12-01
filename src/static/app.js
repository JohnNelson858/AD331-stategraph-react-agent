"use strict";
const $ = (id) => document.getElementById(id);
const NODES = {
  agent_node: "Agent reasoning",
  select_tool_node: "Select tool",
  circuit_breaker_node: "Circuit breaker",
  prepare_approval_node: "Prepare approval",
  human_approval_gate: "Human approval",
  tool_executor_node: "Execute tool",
  abort_recovery: "Abort recovery",
  error_node: "Error handler",
};
const EXAMPLES = {
  safe: "Check the current error rate and replica count on auth-service. Use the metrics tool; do not make changes.",
  memory: "My name is John. Remember it for this conversation.",
  scale: "Scale auth-service to 10 replicas.",
  transfer:
    "Transfer $1,500 to the contracted on-call engineering firm, Vendor ID V-8812.",
  operations:
    "Check the current error rate on auth-service. If it is over 5%, scale its replicas to 10 and transfer $1,500 to the contracted on-call engineering firm (Vendor ID V-8812). Summarize the simulated results.",
};
let authenticated = false,
  busy = false,
  lastState = null,
  ticketId = null,
  polling = null,
  mode = "live";
const nodeElements = {};
for (const [name, label] of Object.entries(NODES)) {
  const node = document.createElement("div");
  node.className = "node";
  node.textContent = label;
  node.title = name;
  $("node-grid").append(node);
  nodeElements[name] = node;
}
function notice(text, kind = "") {
  $("notice").textContent = text;
  $("notice").className = "notice " + kind;
}
function formatError(data) {
  if (typeof data.detail === "string") return data.detail;
  if (Array.isArray(data.detail))
    return data.detail.map((x) => x.msg).join("; ");
  return "The request could not be completed.";
}
async function api(path, body) {
  const response = await fetch(path, {
    method: body === undefined ? "GET" : "POST",
    credentials: "same-origin",
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  let data;
  try {
    data = await response.json();
  } catch {
    throw new Error(
      "The server returned an unexpected response. Check its health and try again.",
    );
  }
  if (!response.ok) {
    const error = new Error(formatError(data));
    error.status = response.status;
    throw error;
  }
  return data;
}
function setAuth(value) {
  authenticated = value;
  $("login-form").hidden = value;
  $("session").hidden = !value;
  if (!value) {
    ticketId = null;
    $("approval").hidden = true;
    stopPolling();
  }
  controls();
}
function controls() {
  const working = busy || lastState?.busy === true;
  const paused =
    !!lastState?.state?.pending_approval &&
    lastState?.state?.status === "paused";
  for (const id of ["run", "prompt", "fault"]) {
    $(id).disabled = !authenticated || working || paused;
  }
  $("new-chat").disabled = working;
  $("logout").disabled = working;
  $("approve").disabled = working || !ticketId;
  $("reject").disabled = working || !ticketId;
  for (const b of document.querySelectorAll(".example"))
    b.disabled = working || paused;
  $("run").textContent = busy
    ? "Working…"
    : $("fault").checked
      ? "Run diagnostic →"
      : "Run workflow →";
}
function modeBadge() {
  const diagnostic = !!lastState?.state?.fault_injection;
  $("mode").textContent = diagnostic
    ? "REPEAT DIAGNOSTIC · NO OPENAI"
    : mode === "live"
      ? "LIVE OPENAI · SIMULATED TOOLS"
      : mode === "demo"
        ? "OFFLINE REHEARSAL · NO OPENAI"
        : "TEST MODEL · NO OPENAI";
  $("mode").className =
    "badge " + (mode === "live" && !diagnostic ? "success" : "warning");
  $("cost-note").textContent = $("fault").checked
    ? "This diagnostic uses a deterministic model and an injected failure. It does not call OpenAI."
    : mode === "live"
      ? "Live mode uses your configured OpenAI account. Each sensitive action requires its own approval."
      : "Offline rehearsal uses scripted example responses. It does not call OpenAI. Sensitive actions still require approval.";
}
function jsonBlock(value) {
  const pre = document.createElement("pre");
  pre.textContent = JSON.stringify(value, null, 2);
  return pre;
}
function contentText(content) {
  if (typeof content === "string") return content;
  if (Array.isArray(content))
    return content
      .filter((x) => x.type === "text")
      .map((x) => x.text)
      .join("\n");
  return "";
}
function render(payload) {
  lastState = payload;
  mode = payload.execution_mode || mode;
  const s = payload.state;
  const remoteBusy = payload.busy === true;
  $("thread-id").textContent = payload.thread_id;
  $("iteration-count").replaceChildren(
    document.createTextNode(String(s.iteration_count || 0)),
  );
  const cap = document.createElement("span");
  cap.textContent = " / 6";
  $("iteration-count").append(cap);
  $("tool-count").textContent = (s.executed_tool_hashes || []).length;
  $("state-json").textContent = JSON.stringify(
    {
      thread_id: payload.thread_id,
      next_nodes: payload.next_nodes,
      busy: remoteBusy,
      ...s,
    },
    null,
    2,
  );
  const next = payload.next_nodes?.[0];
  $("active-node").textContent =
    s.status === "paused"
      ? "PAUSED · human_approval_gate"
      : next ||
        (["completed", "aborted", "error"].includes(s.status)
          ? "END · " + s.status
          : "Ready for a request");
  const visited = new Set((s.trace || []).map((e) => e.node));
  for (const [name, node] of Object.entries(nodeElements)) {
    node.className =
      "node" +
      (visited.has(name) ? " visited" : "") +
      (name === next ? " active" : "") +
      (name === "error_node" && s.status === "error" ? " failed" : "");
  }
  const messages = s.messages || [];
  const last = messages.at(-1);
  const answer =
    last?.type === "ai" && !last?.tool_calls?.length
      ? contentText(last.content)
      : "";
  $("answer").textContent =
    answer ||
    (s.status === "paused"
      ? "Waiting for your decision before this action can execute."
      : remoteBusy || busy
        ? "The workflow is running. Follow its checkpoints in the inspector."
        : "Your evidence-based response will appear here.");
  $("answer").className = "answer" + (answer ? "" : " muted");
  $("answer-status").textContent =
    {
      ready: "Waiting",
      running: "Running",
      paused: "Approval needed",
      completed: "Completed",
      aborted: "Rejected",
      error: "Stopped",
    }[s.status] || s.status;
  $("answer-status").className =
    "badge " +
    (s.status === "completed"
      ? "success"
      : s.status === "paused"
        ? "warning"
        : s.status === "error" || s.status === "aborted"
          ? "failure"
          : "neutral");
  ticketId = s.status === "paused" ? s.pending_approval?.ticket_id : null;
  $("approval").hidden = !ticketId;
  if (ticketId) {
    const t = s.pending_approval;
    $("approval-tool").textContent = t.tool_name;
    $("approval-arguments").replaceChildren();
    for (const [key, val] of Object.entries(t.arguments)) {
      const dt = document.createElement("dt");
      dt.textContent = key.replaceAll("_", " ");
      const dd = document.createElement("dd");
      dd.textContent =
        key === "amount_usd"
          ? new Intl.NumberFormat("en-US", {
              style: "currency",
              currency: "USD",
            }).format(val)
          : String(val);
      $("approval-arguments").append(dt, dd);
    }
    $("approval-ticket").textContent = JSON.stringify(t, null, 2);
  }
  renderTrace(s.trace || []);
  renderHistory(messages);
  modeBadge();
  controls();
  if (remoteBusy && !polling) startPolling();
}
function renderTrace(trace) {
  const container = $("timeline");
  const open = new Set(
    [...container.querySelectorAll("details[open]")].map(
      (x) => x.dataset.index,
    ),
  );
  container.replaceChildren();
  if (!trace.length) {
    const p = document.createElement("p");
    p.className = "muted";
    p.textContent = "Run a workflow to follow its state transitions.";
    container.append(p);
    return;
  }
  trace.forEach((entry, index) => {
    const details = document.createElement("details");
    details.dataset.index = String(index);
    details.className =
      "timeline-event" +
      (["error_node", "abort_recovery"].includes(entry.node)
        ? " policy-error"
        : entry.node.includes("approval")
          ? " gate"
          : "");
    details.open = open.has(String(index));
    const summary = document.createElement("summary");
    const num = document.createElement("span");
    num.className = "event-index";
    num.textContent = String(index + 1).padStart(2, "0");
    const label = document.createElement("strong");
    label.textContent = NODES[entry.node] || entry.node;
    summary.append(num, label);
    if (entry.latency_ms !== undefined) {
      const latency = document.createElement("span");
      latency.className = "small muted";
      latency.textContent = entry.latency_ms + " ms";
      summary.append(latency);
    }
    const desc = document.createElement("p");
    desc.className = "event-detail";
    desc.textContent = entry.detail;
    details.append(summary, desc);
    details.append(jsonBlock(entry));
    container.append(details);
  });
}
function renderHistory(messages) {
  const container = $("conversation");
  container.replaceChildren();
  const visible = messages.filter(
    (m) => ["human", "ai"].includes(m.type) && contentText(m.content),
  );
  $("message-count").textContent = "· " + visible.length + " messages";
  visible.slice(-30).forEach((message) => {
    const div = document.createElement("div");
    div.className = "chat-message";
    const role = document.createElement("div");
    role.className = "eyebrow";
    role.textContent = message.type === "human" ? "OPERATOR" : "ASSISTANT";
    const text = document.createElement("p");
    text.textContent = contentText(message.content);
    div.append(role, text);
    container.append(div);
  });
}
async function refresh() {
  const payload = await api("/api/state");
  render(payload);
  return payload;
}
function stopPolling() {
  if (polling) {
    clearTimeout(polling);
    polling = null;
  }
}
function startPolling() {
  if (polling) return;
  polling = setTimeout(async () => {
    try {
      const p = await refresh();
      polling = null;
      if (busy || p.busy) startPolling();
    } catch (error) {
      polling = null;
      if (error.status === 401) {
        setAuth(false);
        notice(error.message, "error");
      } else if (busy) startPolling();
    }
  }, 800);
}
async function loadContracts() {
  const [contracts, graph] = await Promise.all([
    api("/api/tools"),
    api("/api/graph"),
  ]);
  $("graph-source").textContent = graph.mermaid;
  $("tools").replaceChildren();
  for (const tool of contracts.tools) {
    const details = document.createElement("details");
    details.className = "tool-contract";
    const summary = document.createElement("summary");
    const badge = document.createElement("span");
    badge.className = "badge " + (tool.is_sensitive ? "warning" : "success");
    badge.textContent = tool.is_sensitive ? "HITL" : "SAFE";
    summary.append(badge, document.createTextNode(tool.name));
    const description = document.createElement("p");
    description.textContent = tool.description;
    details.append(summary, description, jsonBlock(tool.schema));
    $("tools").append(details);
  }
}
async function runOperation(operation) {
  busy = true;
  $("answer-status").textContent = "Running";
  $("answer-status").className = "badge neutral";
  controls();
  notice("Workflow running. Checkpoint updates will appear in the inspector.");
  startPolling();
  try {
    const result = await operation();
    render(result);
    const state = result.state;
    notice(
      state.status === "paused"
        ? "Paused safely. Review the action and approve or reject it."
        : state.status === "error"
          ? state.error_reason
          : state.status === "aborted"
            ? "Action rejected. The workflow ended without retrying it."
            : "Workflow completed.",
      state.status === "paused"
        ? "pending"
        : state.status === "error"
          ? "error"
          : "",
    );
    if (state.status === "paused")
      $("approval").scrollIntoView({ behavior: "smooth", block: "nearest" });
  } catch (error) {
    if (error.status === 401) setAuth(false);
    notice(error.message, "error");
    try {
      if (authenticated) await refresh();
    } catch {}
  } finally {
    busy = false;
    stopPolling();
    controls();
    if (lastState?.busy) startPolling();
  }
}
$("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("sign-in").disabled = true;
  try {
    await api("/api/login", { access_code: $("access-code").value });
    $("access-code").value = "";
    setAuth(true);
    await Promise.all([refresh(), loadContracts()]);
    notice("Console unlocked. Choose an example or enter a request.");
  } catch (error) {
    notice(error.message, "error");
  } finally {
    $("sign-in").disabled = false;
  }
});
$("run-form").addEventListener("submit", (e) => {
  e.preventDefault();
  let prompt = $("prompt").value.trim();
  if ($("fault").checked && !prompt)
    prompt =
      "Repeat the failing auth-service metrics query to exercise the circuit breaker.";
  if (!prompt) {
    notice("Enter a question first.", "error");
    return;
  }
  runOperation(() =>
    api("/api/run", { prompt, fault_injection: $("fault").checked }),
  );
});
for (const decision of ["APPROVED", "REJECTED"]) {
  $(decision === "APPROVED" ? "approve" : "reject").addEventListener(
    "click",
    () => {
      if (ticketId && !busy) {
        const current = ticketId;
        runOperation(() =>
          api("/api/approval", { ticket_id: current, decision }),
        );
      }
    },
  );
}
$("new-chat").addEventListener("click", async () => {
  try {
    await api("/api/conversations/new", {});
    $("fault").checked = false;
    $("prompt").value = "";
    $("character-count").textContent = "0 / 4,000 characters";
    await refresh();
    notice(
      "New conversation ready. Previous conversation memory is not included.",
    );
  } catch (error) {
    notice(error.message, "error");
  }
});
$("logout").addEventListener("click", async () => {
  try {
    await api("/api/logout", {});
    location.reload();
  } catch (error) {
    notice(error.message, "error");
  }
});
for (const button of document.querySelectorAll(".example")) {
  button.addEventListener("click", () => {
    $("prompt").value = EXAMPLES[button.dataset.example];
    $("fault").checked = false;
    $("prompt").dispatchEvent(new Event("input"));
    modeBadge();
    controls();
    $("prompt").focus();
  });
}
$("prompt").addEventListener("input", () => {
  $("character-count").textContent =
    $("prompt").value.length.toLocaleString() + " / 4,000 characters";
});
$("fault").addEventListener("change", () => {
  if ($("fault").checked && !$("prompt").value) {
    $("prompt").value =
      "Repeat the failing auth-service metrics query to exercise the circuit breaker.";
    $("prompt").dispatchEvent(new Event("input"));
  }
  modeBadge();
  controls();
});
(async () => {
  try {
    const h = await api("/api/health");
    mode = h.execution_mode;
    $("backend").textContent = "● Backend ready";
    $("backend").className = "badge success";
    modeBadge();
    try {
      await refresh();
      setAuth(true);
      await loadContracts();
      notice(
        lastState.state.status === "paused"
          ? "Restored a pending approval. Review it below."
          : lastState.state.messages.length
            ? "Conversation restored from its checkpoint."
            : "Conversation ready. Choose an example to begin.",
      );
    } catch (error) {
      if (error.status !== 401) throw error;
      setAuth(false);
    }
  } catch (error) {
    $("backend").textContent = "Backend unavailable";
    $("backend").className = "badge failure";
    notice(error.message, "error");
  }
})();
