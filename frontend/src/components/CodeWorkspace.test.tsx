import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { CodeWorkspace } from "./CodeWorkspace";
import type { GitWorkspaceStatus, GitWriteContext } from "../types";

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

const CONTEXT: GitWriteContext = {
  project_id: "prj-1",
  full_name: "RZTL/pilot-sandbox",
  current_branch: "main",
  default_branch: "main",
  branch_protected: true,
  branch_on_remote: true,
  local_branches: ["main"],
  remote_branches: ["main"],
  protected_branches: ["main"],
  identity_name: "Lab Researcher",
  identity_email: "lab@example.test",
  identity_detail: "",
  ahead: 1,
  behind: 2,
};

const FEATURE_BRANCH = "feature/harness-test";

const FEATURE_CONTEXT: GitWriteContext = {
  ...CONTEXT,
  current_branch: FEATURE_BRANCH,
  branch_protected: false,
  branch_on_remote: false,
  local_branches: ["main", FEATURE_BRANCH],
  remote_branches: ["main"],
  ahead: 0,
  behind: 0,
};

const PUSHED_CONTEXT: GitWriteContext = {
  ...FEATURE_CONTEXT,
  branch_on_remote: true,
  remote_branches: ["main", FEATURE_BRANCH],
};

const FEATURE_CLEAN: GitWorkspaceStatus = {
  ...CLEAN,
  branch: FEATURE_BRANCH,
  upstream: `origin/${FEATURE_BRANCH}`,
};

const FEATURE_DIRTY: GitWorkspaceStatus = {
  ...STATUS,
  branch: FEATURE_BRANCH,
  upstream: `origin/${FEATURE_BRANCH}`,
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

function routes(
  overrides: Record<string, Handler>,
  context: GitWriteContext | (() => GitWriteContext) = CONTEXT,
) {
  return {
    "GET /api/gitea/workspaces/prj-1": () => jsonResponse(STATUS),
    "GET /api/gitea/workspaces/prj-1/write-context": () =>
      jsonResponse(typeof context === "function" ? context() : context),
    ...overrides,
  };
}

function postBody(calls: Array<{ url: string; init: RequestInit }>) {
  const post = calls.find((call) => call.init.method === "POST");
  expect(post).toBeTruthy();
  return JSON.parse(String(post?.init.body)) as Record<string, unknown>;
}

beforeEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("CodeWorkspace", () => {
  it("shows branch, changes, diffstat, and the last commit", async () => {
    installFetch(routes({}));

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

  it("shows protection and identity from the write context", async () => {
    installFetch(routes({}));

    render(<CodeWorkspace projectId="prj-1" onBack={vi.fn()} />);

    expect(await screen.findByText("当前分支受保护")).toBeInTheDocument();
    expect(
      screen.getByText("Lab Researcher <lab@example.test>"),
    ).toBeInTheDocument();
    expect(screen.getByText("已推送")).toBeInTheDocument();
  });

  it("runs fetch explicitly and shows the updated workspace", async () => {
    const calls = installFetch(
      routes({
        "POST /api/gitea/workspaces/prj-1/fetch": () =>
          jsonResponse({
            ok: true,
            message: "已从 RZTL/pilot-sandbox 执行 fetch。",
            output: "From 127.0.0.1:13000\n",
            output_truncated: false,
            workspace: CLEAN,
          }),
      }),
    );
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
    const calls = installFetch(
      routes({
        "GET /api/gitea/workspaces/prj-1": () => jsonResponse(CLEAN),
      }),
    );
    const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(false);
    const user = userEvent.setup();

    render(<CodeWorkspace projectId="prj-1" onBack={vi.fn()} />);
    await screen.findByText("工作区干净，没有未提交变更。");
    await user.click(screen.getByRole("button", { name: "Pull --ff-only" }));

    expect(confirmSpy).toHaveBeenCalled();
    expect(calls.some((call) => call.init.method === "POST")).toBe(false);
  });

  it("loads a full diff on demand", async () => {
    installFetch(
      routes({
        "GET /api/gitea/workspaces/prj-1/diff": () =>
          jsonResponse({
            project_id: "prj-1",
            full_name: "RZTL/pilot-sandbox",
            diff: "diff --git a/docs/readme.md b/docs/readme.md\n-old\n+new",
            truncated: false,
          }),
      }),
    );
    const user = userEvent.setup();

    render(<CodeWorkspace projectId="prj-1" onBack={vi.fn()} />);
    await screen.findByText("docs/readme.md");
    expect(screen.queryByText(/\+new/)).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "读取 diff" }));

    expect(await screen.findByText(/\+new/)).toBeInTheDocument();
  });

  it("keeps backend errors visible after a failed pull", async () => {
    installFetch(
      routes({
        "GET /api/gitea/workspaces/prj-1": () => jsonResponse(CLEAN),
        "POST /api/gitea/workspaces/prj-1/pull": () =>
          jsonResponse({ detail: "工作区有未提交变更，拒绝 pull。" }, 409),
      }),
    );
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

  it("blocks commit and push on the protected default branch", async () => {
    installFetch(routes({}));

    render(<CodeWorkspace projectId="prj-1" onBack={vi.fn()} />);
    await screen.findByText("2 项");

    expect(
      screen.getByText(/当前分支受保护或为默认分支，不能提交/),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "提交所选文件" }),
    ).toBeDisabled();
    expect(screen.getByRole("button", { name: "确认并推送" })).toBeDisabled();
  });

  it("creates a feature branch from the selected base", async () => {
    let context = CONTEXT;
    const calls = installFetch(
      routes(
        {
          "GET /api/gitea/workspaces/prj-1": () => jsonResponse(CLEAN),
          "POST /api/gitea/workspaces/prj-1/branches": () => {
            context = FEATURE_CONTEXT;
            return jsonResponse({
              ok: true,
              message: `已从 main 创建并切换到 ${FEATURE_BRANCH}。`,
              branch: FEATURE_BRANCH,
              base: "main",
              output: `Switched to a new branch '${FEATURE_BRANCH}'\n`,
              output_truncated: false,
              workspace: FEATURE_CLEAN,
            });
          },
        },
        () => context,
      ),
    );
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const user = userEvent.setup();

    render(<CodeWorkspace projectId="prj-1" onBack={vi.fn()} />);
    await screen.findByText("工作区干净，没有未提交变更。");
    await user.type(screen.getByLabelText("新分支名"), FEATURE_BRANCH);
    await user.click(
      screen.getByRole("button", { name: "创建并切换分支" }),
    );

    expect(
      await screen.findByText(`已从 main 创建并切换到 ${FEATURE_BRANCH}。`),
    ).toBeInTheDocument();
    expect(postBody(calls)).toEqual({ name: FEATURE_BRANCH, base: "main" });
    expect(await screen.findByText("当前分支可写")).toBeInTheDocument();
  });

  it("commits only the selected files with the local identity", async () => {
    const calls = installFetch(
      routes(
        {
          "GET /api/gitea/workspaces/prj-1": () =>
            jsonResponse(FEATURE_DIRTY),
          "POST /api/gitea/workspaces/prj-1/commit": () =>
            jsonResponse({
              ok: true,
              message: `已提交 abc1234：Update docs`,
              commit: "abc1234def5678",
              author: "Lab Researcher <lab@example.test>",
              output: "[feature/harness-test abc1234] Update docs\n",
              output_truncated: false,
              workspace: FEATURE_CLEAN,
            }),
        },
        FEATURE_CONTEXT,
      ),
    );
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const user = userEvent.setup();

    render(<CodeWorkspace projectId="prj-1" onBack={vi.fn()} />);
    await screen.findByText("docs/readme.md");
    await user.click(screen.getByLabelText("选择 docs/readme.md"));
    await user.type(screen.getByLabelText("提交信息"), "Update docs");
    await user.click(
      screen.getByRole("button", { name: "提交所选文件" }),
    );

    expect(
      await screen.findByText("已提交 abc1234：Update docs"),
    ).toBeInTheDocument();
    expect(postBody(calls)).toEqual({
      message: "Update docs",
      paths: ["docs/readme.md"],
    });
  });

  it("does not push until the user confirms, then reports the audit result", async () => {
    const calls = installFetch(
      routes(
        {
          "GET /api/gitea/workspaces/prj-1": () =>
            jsonResponse(FEATURE_CLEAN),
          "POST /api/gitea/workspaces/prj-1/push": () =>
            jsonResponse({
              ok: true,
              message: `已推送 ${FEATURE_BRANCH}，审计已记录。`,
              branch: FEATURE_BRANCH,
              output: "To http://127.0.0.1:13000/RZTL/pilot-sandbox.git\n",
              output_truncated: false,
              workspace: FEATURE_CLEAN,
            }),
        },
        FEATURE_CONTEXT,
      ),
    );
    vi.spyOn(window, "confirm")
      .mockReturnValueOnce(false)
      .mockReturnValueOnce(true);
    const user = userEvent.setup();

    render(<CodeWorkspace projectId="prj-1" onBack={vi.fn()} />);
    await screen.findByText("工作区干净，没有未提交变更。");
    const push = screen.getByRole("button", { name: "确认并推送" });
    await user.click(push);

    expect(calls.some((call) => call.init.method === "POST")).toBe(false);

    await user.click(push);
    expect(
      await screen.findByText(`已推送 ${FEATURE_BRANCH}，审计已记录。`),
    ).toBeInTheDocument();
    expect(postBody(calls)).toEqual({ confirm: true });
  });

  it("creates a pull request and shows the link without merging", async () => {
    installFetch(
      routes(
        {
          "GET /api/gitea/workspaces/prj-1": () =>
            jsonResponse(FEATURE_CLEAN),
          "POST /api/gitea/workspaces/prj-1/pull-requests": () =>
            jsonResponse({
              ok: true,
              message: "PR #7 已创建：Update docs。Harness 不会自动合并或删除分支。",
              pull: {
                number: 7,
                title: "Update docs",
                state: "open",
                user: "vista777-nk",
                head: FEATURE_BRANCH,
                base: "main",
                updated_at: "2026-12-02T10:00:00+08:00",
                html_url:
                  "http://127.0.0.1:13000/RZTL/pilot-sandbox/pulls/7",
              },
            }),
        },
        PUSHED_CONTEXT,
      ),
    );
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const user = userEvent.setup();

    render(<CodeWorkspace projectId="prj-1" onBack={vi.fn()} />);
    await screen.findByText("工作区干净，没有未提交变更。");
    await user.type(screen.getByLabelText("标题"), "Update docs");
    await user.click(
      screen.getByRole("button", { name: "确认并创建 PR" }),
    );

    const link = await screen.findByRole("link", { name: "Update docs" });
    expect(link).toHaveAttribute(
      "href",
      "http://127.0.0.1:13000/RZTL/pilot-sandbox/pulls/7",
    );
    expect(screen.queryByRole("button", { name: /合并/ })).not.toBeInTheDocument();
  });
});
