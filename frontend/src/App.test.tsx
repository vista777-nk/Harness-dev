import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import App from "./App";
import type { ActionView, Event, Health, PolicySummary, Project, Run } from "./types";

const HEALTH: Health = {
  status: "ok",
  version: "0.0.1",
  pid: 4242,
  port: 4276,
  started_at: "2026-11-29T00:00:00.000+00:00",
};

const RUN: Run = {
  id: "run-1",
  title: "实验作业2 · 基线复跑",
  project: "University studies/机器学习/实验作业2",
  model: "deepseek-chat",
  workspace_id: "",
  metadata: { ui: "react" },
  status: "created",
  created_at: "2026-11-29T00:00:00.000+00:00",
  updated_at: "2026-11-29T00:00:00.000+00:00",
};

const POLICY_SUMMARY: PolicySummary = {
  path: "C:/Users/example/AppData/Local/Harness/policies.toml",
  exists: false,
  default_decision: "deny",
  fingerprint: "",
  projects: [],
  issues: [],
};

const FIRST_EVENT: Event = {
  seq: 1,
  run_id: "run-1",
  ts: "2026-11-29T00:00:01.000+00:00",
  type: "run.created",
  payload: { title: RUN.title },
};

const PROJECT: Project = {
  id: "prj-1",
  name: "demo",
  root: "F:\\linux\\Documents\\demo",
  allowed_tools: ["run_command"],
  created_at: "2026-11-29T00:00:00.000+00:00",
  updated_at: "2026-11-29T00:00:00.000+00:00",
};

const PENDING_ACTION: ActionView = {
  id: "act-1",
  run_id: "run-1",
  project_id: PROJECT.id,
  project_name: PROJECT.name,
  workspace_id: "",
  workspace_name: "",
  target_kind: "windows_local",
  target_root: "",
  target_distro: "",
  pid_scope: "process",
  stop_result: "",
  tool: "run_command",
  argv: ["python", "-c", "print(1)"],
  path: "",
  resolved_path: "",
  resolved_executable: "C:\\Python313\\python.exe",
  cwd: ".",
  timeout_seconds: 30,
  expected_exit_code: 0,
  purpose: "只读冒烟",
  status: "pending_approval",
  created_at: "2026-11-29T00:02:00.000+00:00",
  updated_at: "2026-11-29T00:02:00.000+00:00",
  approved_at: null,
  approval_note: "",
  approval_source: "manual",
  grant_id: "",
  cancel_note: "",
  started_at: null,
  finished_at: null,
  pid: null,
  exit_code: null,
  duration_ms: null,
  timed_out: false,
  cancel_requested: false,
  stdout_artifact: null,
  stderr_artifact: null,
  stdout_bytes: 0,
  stderr_bytes: 0,
  stdout_truncated: false,
  stderr_truncated: false,
  file_artifact: null,
  file_size: 0,
  file_sha256: "",
  file_entries: [],
  file_truncated: false,
  error_type: "",
  error_detail: "",
  policy_mode: "unconfigured",
  policy_fingerprint: "",
  stdout_preview: "",
  stderr_preview: "",
  file_preview: "",
};

class FakeEventSource {
  static CLOSED = 2;
  static instances: FakeEventSource[] = [];

  readonly url: string;
  readyState = 0;
  onopen: (() => void) | null = null;
  onmessage: ((message: { data: string }) => void) | null = null;
  onerror: (() => void) | null = null;

  constructor(url: string, init?: { withCredentials?: boolean }) {
    this.url = url;
    expect(init?.withCredentials).toBe(true);
    FakeEventSource.instances.push(this);
  }

  open(): void {
    this.readyState = 1;
    this.onopen?.();
  }

  emit(event: Event): void {
    this.onmessage?.({ data: JSON.stringify(event) });
  }

  close(): void {
    this.readyState = FakeEventSource.CLOSED;
  }
}

function jsonResponse(body: unknown, status = 200): Response {
  const text = JSON.stringify(body);
  return {
    ok: status >= 200 && status < 300,
    status,
    statusText: status === 200 ? "OK" : "ERROR",
    headers: { get: () => "application/json" },
    json: async () => JSON.parse(text) as unknown,
    text: async () => text,
  } as unknown as Response;
}

type Handler = () => Response;

function installFetch(routes: Record<string, Handler>) {
  const calls: Array<{ url: string; init: RequestInit }> = [];
  const fetchMock = vi.fn(
    async (input: RequestInfo | URL, init: RequestInit = {}) => {
      const url = String(input);
      calls.push({ url, init });
      const handler = routes[`${init.method ?? "GET"} ${url}`];
      if (!handler) {
        throw new Error(`unexpected request: ${init.method ?? "GET"} ${url}`);
      }
      return handler();
    },
  );
  vi.stubGlobal("fetch", fetchMock);
  return calls;
}

beforeEach(() => {
  window.history.replaceState(null, "", "/");
  window.localStorage.clear();
  document.documentElement.removeAttribute("data-theme");
  FakeEventSource.instances = [];
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  vi.stubGlobal("EventSource", FakeEventSource);
});

describe("App", () => {
  it("lists runs, loads detail, and appends live SSE events", async () => {
    installFetch({
      "GET /api/health": () => jsonResponse(HEALTH),
      "GET /api/runs": () => jsonResponse([RUN]),
      "GET /api/credentials": () => jsonResponse([]),
      "GET /api/policies": () => jsonResponse(POLICY_SUMMARY),
      "GET /api/projects": () => jsonResponse([PROJECT]),
      "GET /api/runs/run-1": () => jsonResponse(RUN),
      "GET /api/runs/run-1/events": () => jsonResponse([FIRST_EVENT]),
      "GET /api/runs/run-1/actions": () => jsonResponse([PENDING_ACTION]),
      "GET /api/runs/run-1/agent": () => jsonResponse(null),
    });

    const user = userEvent.setup();
    render(<App />);

    await user.click(
      await screen.findByRole("button", { name: /实验作业2 · 基线复跑/ }),
    );

    expect(
      await screen.findByRole("heading", { name: RUN.title }),
    ).toBeInTheDocument();
    expect(await screen.findByText("#1")).toBeInTheDocument();
    expect(await screen.findByText("待批准")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "批准" }),
    ).toBeDisabled();

    await waitFor(() => expect(FakeEventSource.instances).toHaveLength(1));
    const source = FakeEventSource.instances[0];
    expect(source.url).toBe("/api/runs/run-1/stream?after=1");

    await act(async () => source.open());
    expect(await screen.findByText("实时连接")).toBeInTheDocument();

    await act(async () =>
      source.emit({
        seq: 2,
        run_id: "run-1",
        ts: "2026-11-29T00:00:02.000+00:00",
        type: "note",
        payload: { text: "实时追加" },
      }),
    );

    expect(await screen.findByText("#2")).toBeInTheDocument();
    expect(await screen.findByText(/实时追加/)).toBeInTheDocument();
  });

  it("attaches to a run from ?run= without clicking the list", async () => {
    window.history.replaceState(null, "", "/?run=run-1");
    installFetch({
      "GET /api/health": () => jsonResponse(HEALTH),
      "GET /api/runs": () => jsonResponse([RUN]),
      "GET /api/credentials": () => jsonResponse([]),
      "GET /api/policies": () => jsonResponse(POLICY_SUMMARY),
      "GET /api/projects": () => jsonResponse([PROJECT]),
      "GET /api/runs/run-1": () => jsonResponse(RUN),
      "GET /api/runs/run-1/events": () => jsonResponse([FIRST_EVENT]),
      "GET /api/runs/run-1/actions": () => jsonResponse([]),
      "GET /api/runs/run-1/agent": () => jsonResponse(null),
    });

    render(<App />);

    expect(
      await screen.findByRole("heading", { name: RUN.title }),
    ).toBeInTheDocument();
    expect(await screen.findByText("#1")).toBeInTheDocument();
    expect(window.location.search).toBe("?run=run-1");
  });

  it("opens a run by pasted task ID", async () => {
    installFetch({
      "GET /api/health": () => jsonResponse(HEALTH),
      "GET /api/runs": () => jsonResponse([RUN]),
      "GET /api/credentials": () => jsonResponse([]),
      "GET /api/policies": () => jsonResponse(POLICY_SUMMARY),
      "GET /api/projects": () => jsonResponse([PROJECT]),
      "GET /api/runs/run-1": () => jsonResponse(RUN),
      "GET /api/runs/run-1/events": () => jsonResponse([FIRST_EVENT]),
      "GET /api/runs/run-1/actions": () => jsonResponse([]),
      "GET /api/runs/run-1/agent": () => jsonResponse(null),
    });

    const user = userEvent.setup();
    render(<App />);

    await user.type(screen.getByLabelText("按任务 ID 接回"), "run-1");
    await user.click(screen.getByRole("button", { name: "接回" }));

    expect(
      await screen.findByRole("heading", { name: RUN.title }),
    ).toBeInTheDocument();
    expect(window.location.search).toBe("?run=run-1");
  });

  it("stops the backend after confirmation", async () => {
    const calls = installFetch({
      "GET /api/health": () => jsonResponse(HEALTH),
      "GET /api/runs": () => jsonResponse([]),
      "GET /api/credentials": () => jsonResponse([]),
      "GET /api/policies": () => jsonResponse(POLICY_SUMMARY),
      "GET /api/projects": () => jsonResponse([]),
      "POST /api/shutdown": () => jsonResponse({ status: "stopping" }),
    });
    const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(true);
    const user = userEvent.setup();

    render(<App />);

    await screen.findByText("v0.0.1 · 4276 · pid 4242");
    await user.click(screen.getByRole("button", { name: "停止后台" }));

    expect(confirmSpy).toHaveBeenCalled();
    expect(
      await screen.findByRole("heading", { name: "Harness 已停止" }),
    ).toBeInTheDocument();
    expect(
      calls.some(
        (call) =>
          call.url === "/api/shutdown" && call.init.method === "POST",
      ),
    ).toBe(true);
  });

  it("toggles the theme and switches control tabs", async () => {
    installFetch({
      "GET /api/health": () => jsonResponse(HEALTH),
      "GET /api/runs": () => jsonResponse([]),
      "GET /api/credentials": () => jsonResponse([]),
      "GET /api/policies": () => jsonResponse(POLICY_SUMMARY),
      "GET /api/projects": () => jsonResponse([]),
    });
    const user = userEvent.setup();
    render(<App />);

    await screen.findByText("还没有任务。点击上方「新建任务」，在运行控制中登记一条。");
    await user.click(
      screen.getByRole("button", { name: "切换到深色主题" }),
    );
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(window.localStorage.getItem("harness-theme")).toBe("dark");

    await user.click(screen.getByRole("button", { name: "策略" }));
    expect(
      screen.getByRole("heading", { name: "数据出机策略" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: "新建任务" }),
    ).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "隐藏控制" }));
    const controls = document.getElementById("run-controls");
    expect(controls).not.toBeNull();
    expect(controls).toHaveAttribute("hidden");
    expect(controls).not.toBeVisible();
  });

  it("collapses secondary run panels until they are opened", async () => {
    installFetch({
      "GET /api/health": () => jsonResponse(HEALTH),
      "GET /api/runs": () => jsonResponse([RUN]),
      "GET /api/credentials": () => jsonResponse([]),
      "GET /api/policies": () => jsonResponse(POLICY_SUMMARY),
      "GET /api/projects": () => jsonResponse([PROJECT]),
      "GET /api/runs/run-1": () => jsonResponse(RUN),
      "GET /api/runs/run-1/events": () => jsonResponse([FIRST_EVENT]),
      "GET /api/runs/run-1/actions": () => jsonResponse([]),
      "GET /api/runs/run-1/agent": () => jsonResponse(null),
    });

    const user = userEvent.setup();
    render(<App />);

    await user.click(
      await screen.findByRole("button", { name: /实验作业2 · 基线复跑/ }),
    );
    await screen.findByRole("heading", { name: RUN.title });

    const disclosures = document.querySelectorAll("details.disclosure");
    const checkpoints = disclosures[0];
    const execution = disclosures[1];
    expect(checkpoints).not.toHaveAttribute("open");
    expect(execution).not.toHaveAttribute("open");
    expect(
      screen.getByRole("heading", { name: "事件时间线" }),
    ).toBeInTheDocument();

    await user.click(screen.getByText("执行与动作"));
    expect(execution).toHaveAttribute("open");
  });

  it("starts with the control drawer closed on narrow screens", async () => {
    vi.stubGlobal(
      "matchMedia",
      (query: string) =>
        ({
          matches: query.includes("max-width"),
          media: query,
          addEventListener: () => undefined,
          removeEventListener: () => undefined,
        }) as unknown as MediaQueryList,
    );
    installFetch({
      "GET /api/health": () => jsonResponse(HEALTH),
      "GET /api/runs": () => jsonResponse([]),
      "GET /api/credentials": () => jsonResponse([]),
      "GET /api/policies": () => jsonResponse(POLICY_SUMMARY),
      "GET /api/projects": () => jsonResponse([]),
    });

    render(<App />);

    await screen.findByText(
      "还没有任务。点击上方「新建任务」，在运行控制中登记一条。",
    );
    expect(document.getElementById("run-controls")).toHaveAttribute("hidden");
  });

  it("loads Gitea status and repositories when the tab is opened", async () => {
    installFetch({
      "GET /api/health": () => jsonResponse(HEALTH),
      "GET /api/runs": () => jsonResponse([]),
      "GET /api/credentials": () => jsonResponse([]),
      "GET /api/policies": () => jsonResponse(POLICY_SUMMARY),
      "GET /api/projects": () => jsonResponse([]),
      "GET /api/gitea/status": () =>
        jsonResponse({
          configured: true,
          base_url: "http://127.0.0.1:13000",
          provider: "gitea",
          profile: "lab",
          reachable: true,
          authenticated: true,
          version: "28.4.0",
          user: { login: "vista777-nk", full_name: "Lab Researcher" },
          detail: "",
          checked_at: "2026-12-02T12:00:00+00:00",
        }),
      "GET /api/gitea/workspaces": () =>
        jsonResponse({ workspaces: [], warnings: [] }),
      "GET /api/gitea/repos": () =>
        jsonResponse({
          repos: [
            {
              id: 17,
              owner: "RZTL",
              name: "pilot-sandbox",
              full_name: "RZTL/pilot-sandbox",
              private: true,
              description: "integration sandbox",
              default_branch: "main",
              html_url: "http://127.0.0.1:13000/RZTL/pilot-sandbox",
              updated_at: "2026-12-02T10:00:00+08:00",
            },
          ],
          truncated: false,
        }),
    });

    const user = userEvent.setup();
    render(<App />);

    await user.click(screen.getByRole("button", { name: "Gitea" }));

    expect(await screen.findByText("已连接 · v28.4.0")).toBeInTheDocument();
    expect(await screen.findByText("RZTL/pilot-sandbox")).toBeInTheDocument();
  });

  it("opens a full-width code workspace from a local Gitea workspace", async () => {
    const workspace = {
      project_id: PROJECT.id,
      project_name: PROJECT.name,
      root: PROJECT.root,
      owner: "RZTL",
      repo: "pilot-sandbox",
      full_name: "RZTL/pilot-sandbox",
      remote_url: "http://127.0.0.1:13000/RZTL/pilot-sandbox.git",
      branch: "main",
      upstream: "origin/main",
      ahead: 1,
      behind: 0,
      dirty: true,
      change_count: 1,
      last_commit: "abc1234",
      last_commit_subject: "Initial import",
      last_commit_author: "Lab Researcher",
      last_commit_at: "2026-12-02T09:00:00+08:00",
    };
    installFetch({
      "GET /api/health": () => jsonResponse(HEALTH),
      "GET /api/runs": () => jsonResponse([]),
      "GET /api/credentials": () => jsonResponse([]),
      "GET /api/policies": () => jsonResponse(POLICY_SUMMARY),
      "GET /api/projects": () => jsonResponse([PROJECT]),
      "GET /api/gitea/status": () =>
        jsonResponse({
          configured: true,
          base_url: "http://127.0.0.1:13000",
          provider: "gitea",
          profile: "lab",
          reachable: true,
          authenticated: true,
          version: "28.4.0",
          user: { login: "vista777-nk", full_name: "Lab Researcher" },
          detail: "",
          checked_at: "2026-12-02T12:00:00+00:00",
        }),
      "GET /api/gitea/repos": () =>
        jsonResponse({ repos: [], truncated: false }),
      "GET /api/gitea/workspaces": () =>
        jsonResponse({ workspaces: [workspace], warnings: [] }),
      "GET /api/gitea/workspaces/prj-1": () =>
        jsonResponse({
          ...workspace,
          changes: [
            { code: ".M", path: "docs/readme.md", kind: "tracked" },
          ],
          changes_truncated: false,
          diffstat: " docs/readme.md | 2 +-",
          diffstat_truncated: false,
        }),
    });

    const user = userEvent.setup();
    render(<App />);

    await user.click(screen.getByRole("button", { name: "Gitea" }));
    expect(await screen.findByText("demo")).toBeInTheDocument();
    await user.click(
      await screen.findByRole("button", { name: "打开代码工作区" }),
    );

    expect(
      await screen.findByRole("main", { name: "Gitea 代码工作区" }),
    ).toBeInTheDocument();
    expect(
      await screen.findByRole("heading", { name: "RZTL/pilot-sandbox" }),
    ).toBeInTheDocument();
    expect(screen.getByText("docs/readme.md")).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "运行控制" }),
    ).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "← 返回工作台" }));
    expect(await screen.findByText("已连接 · v28.4.0")).toBeInTheDocument();
  });

  it("shows a success banner after cloning a Gitea repository", async () => {
    const repo = {
      id: 17,
      owner: "RZTL",
      name: "pilot-sandbox",
      full_name: "RZTL/pilot-sandbox",
      private: true,
      description: "integration sandbox",
      default_branch: "main",
      html_url: "http://127.0.0.1:13000/RZTL/pilot-sandbox",
      updated_at: "2026-12-02T10:00:00+08:00",
    };
    const workspace = {
      project_id: PROJECT.id,
      project_name: PROJECT.name,
      root: PROJECT.root,
      owner: "RZTL",
      repo: "pilot-sandbox",
      full_name: "RZTL/pilot-sandbox",
      remote_url: "http://127.0.0.1:13000/RZTL/pilot-sandbox.git",
      branch: "main",
      upstream: "origin/main",
      ahead: 0,
      behind: 0,
      dirty: false,
      change_count: 0,
      last_commit: "abc1234",
      last_commit_subject: "Initial import",
      last_commit_author: "Lab Researcher",
      last_commit_at: "2026-12-02T09:00:00+08:00",
    };
    installFetch({
      "GET /api/health": () => jsonResponse(HEALTH),
      "GET /api/runs": () => jsonResponse([]),
      "GET /api/credentials": () => jsonResponse([]),
      "GET /api/policies": () => jsonResponse(POLICY_SUMMARY),
      "GET /api/projects": () => jsonResponse([PROJECT]),
      "GET /api/gitea/status": () =>
        jsonResponse({
          configured: true,
          base_url: "http://127.0.0.1:13000",
          provider: "gitea",
          profile: "lab",
          reachable: true,
          authenticated: true,
          version: "28.4.0",
          user: { login: "vista777-nk", full_name: "Lab Researcher" },
          detail: "",
          checked_at: "2026-12-02T12:00:00+00:00",
        }),
      "GET /api/gitea/repos": () =>
        jsonResponse({ repos: [repo], truncated: false }),
      "GET /api/gitea/workspaces": () =>
        jsonResponse({ workspaces: [], warnings: [] }),
      "GET /api/gitea/repos/RZTL/pilot-sandbox": () =>
        jsonResponse({
          repo,
          branches: [],
          commits: [],
          pulls: [],
          issues: [],
        }),
      "POST /api/gitea/repos/RZTL/pilot-sandbox/clone": () =>
        jsonResponse(
          {
            project: PROJECT,
            workspace,
            output: "Cloning into...",
            output_truncated: false,
          },
          201,
        ),
      "GET /api/gitea/workspaces/prj-1": () =>
        jsonResponse({
          ...workspace,
          changes: [],
          changes_truncated: false,
          diffstat: "",
          diffstat_truncated: false,
        }),
    });

    const user = userEvent.setup();
    render(<App />);

    await user.click(screen.getByRole("button", { name: "Gitea" }));
    await user.click(
      await screen.findByRole("button", { name: /RZTL\/pilot-sandbox/ }),
    );
    const destination = screen.getByLabelText("完整目标目录（绝对路径）");
    await user.type(destination, "F:\\linux\\Documents\\pilot-sandbox");
    await user.click(
      screen.getByRole("button", { name: "克隆 RZTL/pilot-sandbox" }),
    );

    const text = await screen.findByText(/已克隆 RZTL\/pilot-sandbox 到/);
    const banner = text.closest(".banner");
    expect(banner).not.toBeNull();
    expect(banner).toHaveClass("banner-success");
    expect(banner).toHaveAttribute("role", "status");
  });

  it("creates a run from the form and selects it", async () => {
    const created: Run = {
      ...RUN,
      id: "run-new",
      title: "新实验 · 冒烟",
      project: null,
      model: null,
    };
    const createdEvent: Event = {
      ...FIRST_EVENT,
      run_id: "run-new",
      payload: { title: created.title },
    };
    const calls = installFetch({
      "GET /api/health": () => jsonResponse(HEALTH),
      "GET /api/runs": () => jsonResponse([]),
      "GET /api/credentials": () => jsonResponse([]),
      "GET /api/policies": () => jsonResponse(POLICY_SUMMARY),
      "GET /api/projects": () => jsonResponse([]),
      "POST /api/runs": () => jsonResponse(created, 201),
      "GET /api/runs/run-new": () => jsonResponse(created),
      "GET /api/runs/run-new/events": () => jsonResponse([createdEvent]),
      "GET /api/runs/run-new/actions": () => jsonResponse([]),
      "GET /api/runs/run-new/agent": () => jsonResponse(null),
    });

    const user = userEvent.setup();
    render(<App />);

    await screen.findByText(
      "还没有任务。点击上方「新建任务」，在运行控制中登记一条。",
    );
    await user.type(screen.getByLabelText("标题"), "新实验 · 冒烟");
    await user.click(screen.getByRole("button", { name: "登记任务" }));

    expect(
      await screen.findByRole("heading", { name: "新实验 · 冒烟" }),
    ).toBeInTheDocument();

    const post = calls.find(
      (call) => call.url === "/api/runs" && call.init.method === "POST",
    );
    expect(post).toBeDefined();
    expect(JSON.parse(String(post?.init.body))).toEqual({
      title: "新实验 · 冒烟",
      project: null,
      model: null,
      metadata: { ui: "react" },
    });
  });
});
