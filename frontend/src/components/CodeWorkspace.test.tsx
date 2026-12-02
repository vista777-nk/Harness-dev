import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { CodeWorkspace } from "./CodeWorkspace";
import type { GitWorkspaceStatus } from "../types";

const STATUS: GitWorkspaceStatus = {
  project_id: "prj-1",
  project_name: "demo",
  root: "F:\\linux\\Documents\\demo",
  owner: "RZTL",
  repo: "pilot-sandbox",
  full_name: "RZTL/pilot-sandbox",
  remote_url: "http://127.0.0.1:13000/RZTL/pilot-sandbox.git",
  branch: "main",
  upstream: "origin/main",
  ahead: 1,
  behind: 2,
  dirty: true,
  change_count: 2,
  last_commit: "abc1234",
  last_commit_subject: "Initial import",
  last_commit_author: "Lab Researcher",
  last_commit_at: "2026-12-02T09:00:00+08:00",
  changes: [
    { code: ".M", path: "docs/readme.md", kind: "tracked" },
    { code: "??", path: "notes.txt", kind: "untracked" },
  ],
  changes_truncated: false,
  diffstat: " docs/readme.md | 2 +-\n 1 file changed, 1 insertion(+), 1 deletion(-)",
  diffstat_truncated: false,
};

const CLEAN: GitWorkspaceStatus = {
  ...STATUS,
  dirty: false,
  change_count: 0,
  changes: [],
  diffstat: "",
  ahead: 0,
  behind: 0,
};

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
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("CodeWorkspace", () => {
  it("shows branch, changes, diffstat, and the last commit", async () => {
    installFetch({
      "GET /api/gitea/workspaces/prj-1": () => jsonResponse(STATUS),
    });

    render(<CodeWorkspace projectId="prj-1" onBack={vi.fn()} />);

    expect(
      await screen.findByRole("heading", { name: "RZTL/pilot-sandbox" }),
    ).toBeInTheDocument();
    expect(screen.getByText("origin/main")).toBeInTheDocument();
    expect(screen.getByText("↑1 ↓2")).toBeInTheDocument();
    expect(screen.getByText("2 项")).toBeInTheDocument();
    expect(screen.getByText("docs/readme.md")).toBeInTheDocument();
    expect(screen.getByText("notes.txt")).toBeInTheDocument();
    expect(screen.getByText("未跟踪")).toBeInTheDocument();
    expect(screen.getByText(/1 file changed/)).toBeInTheDocument();
    expect(screen.getByText(/Initial import/)).toBeInTheDocument();
  });

  it("runs fetch explicitly and shows the updated workspace", async () => {
    const calls = installFetch({
      "GET /api/gitea/workspaces/prj-1": () => jsonResponse(STATUS),
      "POST /api/gitea/workspaces/prj-1/fetch": () =>
        jsonResponse({
          ok: true,
          message: "已从 RZTL/pilot-sandbox 执行 fetch。",
          output: "From 127.0.0.1:13000\n",
          output_truncated: false,
          workspace: CLEAN,
        }),
    });
    const user = userEvent.setup();

    render(<CodeWorkspace projectId="prj-1" onBack={vi.fn()} />);
    await screen.findByText("2 项");
    await user.click(screen.getByRole("button", { name: "Fetch" }));

    expect(
      await screen.findByText("已从 RZTL/pilot-sandbox 执行 fetch。"),
    ).toBeInTheDocument();
    expect(screen.getByText(/From 127.0.0.1:13000/)).toBeInTheDocument();
    expect(calls.some((call) => call.init.method === "POST")).toBe(true);
  });

  it("does not call pull until the user confirms", async () => {
    const calls = installFetch({
      "GET /api/gitea/workspaces/prj-1": () => jsonResponse(CLEAN),
    });
    const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(false);
    const user = userEvent.setup();

    render(<CodeWorkspace projectId="prj-1" onBack={vi.fn()} />);
    await screen.findByText("工作区干净，没有未提交变更。");
    await user.click(screen.getByRole("button", { name: "Pull --ff-only" }));

    expect(confirmSpy).toHaveBeenCalled();
    expect(calls.some((call) => call.init.method === "POST")).toBe(false);
  });

  it("loads a full diff on demand", async () => {
    installFetch({
      "GET /api/gitea/workspaces/prj-1": () => jsonResponse(STATUS),
      "GET /api/gitea/workspaces/prj-1/diff": () =>
        jsonResponse({
          project_id: "prj-1",
          full_name: "RZTL/pilot-sandbox",
          diff: "diff --git a/docs/readme.md b/docs/readme.md\n-old\n+new",
          truncated: false,
        }),
    });
    const user = userEvent.setup();

    render(<CodeWorkspace projectId="prj-1" onBack={vi.fn()} />);
    await screen.findByText("docs/readme.md");
    expect(screen.queryByText(/\+new/)).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "读取 diff" }));

    expect(await screen.findByText(/\+new/)).toBeInTheDocument();
  });

  it("keeps backend errors visible after a failed pull", async () => {
    installFetch({
      "GET /api/gitea/workspaces/prj-1": () => jsonResponse(CLEAN),
      "POST /api/gitea/workspaces/prj-1/pull": () =>
        jsonResponse({ detail: "工作区有未提交变更，拒绝 pull。" }, 409),
    });
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const user = userEvent.setup();

    render(<CodeWorkspace projectId="prj-1" onBack={vi.fn()} />);
    await screen.findByText("工作区干净，没有未提交变更。");
    await user.click(screen.getByRole("button", { name: "Pull --ff-only" }));

    await waitFor(() =>
      expect(
        screen.getByText("工作区有未提交变更，拒绝 pull。"),
      ).toBeInTheDocument(),
    );
  });
});
