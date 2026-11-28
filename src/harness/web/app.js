const state = {
  runs: [],
  current: null,
  source: null,
  seen: new Set(),
};

const $ = (id) => document.getElementById(id);

function showBanner(text) {
  const banner = $("auth-banner");
  banner.textContent = text;
  banner.hidden = false;
}

function clearBanner() {
  $("auth-banner").hidden = true;
}

async function api(path, options = {}) {
  const headers = new Headers(options.headers || {});
  if (options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(path, {
    credentials: "same-origin",
    ...options,
    headers,
  });
  if (response.status === 401) {
    showBanner("当前页面没有会话凭据。请从启动器打开，或访问 /bootstrap?token=<runtime.json 中的 token>。");
    throw new Error("unauthorized");
  }
  if (!response.ok) {
    let detail = await response.text();
    try {
      detail = JSON.parse(detail).detail || detail;
    } catch {
      /* keep text */
    }
    throw new Error(`${response.status} ${detail}`);
  }
  const contentType = response.headers.get("content-type") || "";
  return contentType.includes("application/json") ? response.json() : response.text();
}

function formatTime(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

function statusClass(status) {
  return ["running", "succeeded", "failed", "unknown"].includes(status) ? status : "";
}

function setHealth(ok, text) {
  $("health-dot").className = `dot ${ok ? "dot-ok" : "dot-bad"}`;
  $("health-text").textContent = text;
}

async function loadHealth() {
  try {
    const health = await api("/api/health");
    setHealth(true, `v${health.version} · ${health.port} · pid ${health.pid}`);
  } catch (error) {
    setHealth(false, "后台不可达");
    console.error(error);
  }
}

function renderRuns() {
  const list = $("run-list");
  list.replaceChildren();
  $("empty-runs").hidden = state.runs.length > 0;

  for (const run of state.runs) {
    const item = document.createElement("li");
    item.className = "run-item";
    if (state.current && state.current.id === run.id) item.classList.add("active");
    item.addEventListener("click", () => selectRun(run.id).catch(reportError));

    const title = document.createElement("div");
    title.className = "title";
    title.textContent = run.title;

    const sub = document.createElement("div");
    sub.className = "sub";
    const project = document.createElement("span");
    project.textContent = run.project || "未指定项目";
    const status = document.createElement("span");
    status.className = `badge ${statusClass(run.status)}`;
    status.textContent = run.status;
    sub.append(project, status);

    item.append(title, sub);
    list.append(item);
  }
}

async function loadRuns() {
  state.runs = await api("/api/runs");
  renderRuns();
}

function updateDetail(run) {
  $("detail-empty").hidden = true;
  $("detail-view").hidden = false;
  $("run-id").textContent = run.id;
  $("run-title-view").textContent = run.title;
  $("run-meta").textContent = [
    run.project || "未指定项目",
    run.model || "未指定模型",
    `创建 ${formatTime(run.created_at)}`,
  ].join(" · ");
  const badge = $("run-status");
  badge.className = `status ${statusClass(run.status)}`;
  badge.textContent = run.status;
}

function closeStream() {
  if (state.source) {
    state.source.close();
    state.source = null;
  }
  $("stream-state").textContent = "未连接";
}

function appendEvent(event) {
  if (state.seen.has(event.seq)) return;
  state.seen.add(event.seq);

  const item = document.createElement("li");
  item.className = "event";

  const head = document.createElement("div");
  head.className = "event-head";
  const seq = document.createElement("span");
  seq.textContent = `#${event.seq}`;
  const when = document.createElement("span");
  when.textContent = formatTime(event.ts);
  const type = document.createElement("span");
  type.className = "event-type";
  type.textContent = event.type;
  head.append(seq, when, type);

  const payload = document.createElement("pre");
  payload.textContent = JSON.stringify(event.payload, null, 2);

  item.append(head, payload);
  const list = $("event-list");
  list.append(item);
  list.scrollTop = list.scrollHeight;
}

async function selectRun(runId) {
  closeStream();
  clearBanner();
  const run = await api(`/api/runs/${runId}`);
  state.current = run;
  state.seen = new Set();
  $("event-list").replaceChildren();
  updateDetail(run);
  renderRuns();

  const events = await api(`/api/runs/${runId}/events`);
  for (const event of events) appendEvent(event);

  const after = events.length ? events[events.length - 1].seq : 0;
  const source = new EventSource(`/api/runs/${runId}/stream?after=${after}`);
  state.source = source;
  $("stream-state").textContent = "实时连接";
  source.onmessage = (message) => {
    try {
      appendEvent(JSON.parse(message.data));
    } catch (error) {
      console.error("bad event payload", error);
    }
  };
  source.onerror = () => {
    $("stream-state").textContent =
      source.readyState === EventSource.CLOSED ? "连接已断开" : "重连中";
  };
}

function reportError(error) {
  console.error(error);
  if (error.message !== "unauthorized") {
    showBanner(`操作失败：${error.message}`);
  }
}

$("create-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const run = await api("/api/runs", {
      method: "POST",
      body: JSON.stringify({
        title: $("run-title").value.trim(),
        project: $("run-project").value.trim() || null,
        model: $("run-model").value.trim() || null,
        metadata: { ui: "m0" },
      }),
    });
    $("create-form").reset();
    await loadRuns();
    await selectRun(run.id);
  } catch (error) {
    reportError(error);
  }
});

$("note-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!state.current) return;
  const text = $("note-text").value.trim();
  if (!text) return;
  try {
    await api(`/api/runs/${state.current.id}/events`, {
      method: "POST",
      body: JSON.stringify({ type: "note", payload: { text } }),
    });
    $("note-text").value = "";
  } catch (error) {
    reportError(error);
  }
});

document.querySelectorAll("[data-status]").forEach((button) => {
  button.addEventListener("click", async () => {
    if (!state.current) return;
    try {
      const run = await api(`/api/runs/${state.current.id}`, {
        method: "PATCH",
        body: JSON.stringify({ status: button.dataset.status }),
      });
      state.current = run;
      updateDetail(run);
      await loadRuns();
    } catch (error) {
      reportError(error);
    }
  });
});

$("refresh-runs").addEventListener("click", () => loadRuns().catch(reportError));

async function init() {
  await loadHealth();
  try {
    await loadRuns();
  } catch (error) {
    reportError(error);
  }
}

init();
