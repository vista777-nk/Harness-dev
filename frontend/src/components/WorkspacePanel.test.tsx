import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { WorkspacePanel } from "./WorkspacePanel";
import type { Project, Workspace, WorkspaceProbe } from "../types";

const PROJECT: Project = {
  id: "a".repeat(32),
  name: "研究",
  root: "F:\\linux\\Documents\\研究",
  allowed_tools: [],
  created_at: "2026-12-04T09:00:00.000+00:00",
  updated_at: "2026-12-04T09:00:00.000+00:00",
};

const WORKSPACE: Workspace = {
  id: "b".repeat(32),
  project_id: PROJECT.id,
  name: "WSL 开发",
  kind: "wsl2",
  root: "/home/researcher/project",
  distro: "Ubuntu-26.04",
  created_at: "2026-12-04T09:00:00.000+00:00",
  updated_at: "2026-12-04T09:00:00.000+00:00",
};

const PROBE: WorkspaceProbe = {
  workspace_id: WORKSPACE.id,
  project_id: PROJECT.id,
  kind: "wsl2",
  reachable: true,
  root_exists: true,
  checked_at: "2026-12-04T10:00:00.000+00:00",
  os: "Linux",
  arch: "x86_64",
  distro: "Ubuntu 26.04 LTS",
  shell: "/bin/bash",
  python: "Python 3.13.7",
  git: "git version 2.43.0",
  error_type: "",
  error_detail: "",
  capabilities: {
    probe: true,
    run: false,
    read: false,
    write: false,
    git: true,
    process: false,
    desktop: false,
  },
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

type Route = (url: string, init: RequestInit) => Response | undefined;

function installFetch(route: Route) {
  const calls: Array<{ url: string; init: RequestInit }> = [];
  const fetchMock = vi.fn(
    async (input: RequestInfo | URL, init: RequestInit = {}) => {
      const url = String(input);
      calls.push({ url, init });
      const response = route(url, init);
      if (!response) {
        throw new Error(`unexpected request: ${init.method ?? "GET"} ${url}`);
      }
      return response;
    },
  );
  vi.stubGlobal("fetch", fetchMock);
  return calls;
}

beforeEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("WorkspacePanel", () => {
  it("lists workspaces and renders a probe result", async () => {
    const calls = installFetch((url, init) => {
      if (url === "/api/workspaces" && (init.method ?? "GET") === "GET") {
        return jsonResponse([WORKSPACE]);
      }
      if (
        url === `/api/workspaces/${WORKSPACE.id}/probe` &&
        init.method === "POST"
      ) {
        return jsonResponse(PROBE);
      }
      return undefined;
    });
    const user = userEvent.setup();

    render(<WorkspacePanel projects={[PROJECT]} />);

    expect(await screen.findByText("WSL 开发")).toBeInTheDocument();
    expect(
      screen.getByText("WSL2", { selector: ".workspace-kind" }),
    ).toBeInTheDocument();
    expect(screen.getByText("/home/researcher/project")).toBeInTheDocument();
    expect(screen.getByText(/项目：研究/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "探测 WSL 开发" }));

    expect(await screen.findByText("可达")).toBeInTheDocument();
    expect(screen.getByText("Ubuntu 26.04 LTS")).toBeInTheDocument();
    expect(screen.getByText("Python 3.13.7")).toBeInTheDocument();
    expect(screen.getByText(/探测、Git可用/)).toBeInTheDocument();
    expect(screen.getByText(/运行、读取、写入、进程、桌面未开放/)).toBeInTheDocument();
    expect(
      calls.some((call) => call.url.endsWith("/probe") && call.init.method === "POST"),
    ).toBe(true);
  });

  it("registers a WSL2 workspace only when distro is present", async () => {
    const created: Workspace = {
      ...WORKSPACE,
      id: "c".repeat(32),
      name: "第二个 WSL",
      root: "/home/researcher/other",
    };
    const calls = installFetch((url, init) => {
      if (url === "/api/workspaces" && (init.method ?? "GET") === "GET") {
        return jsonResponse([]);
      }
      if (url === "/api/workspaces" && init.method === "POST") {
        return jsonResponse(created, 201);
      }
      return undefined;
    });
    const user = userEvent.setup();

    render(<WorkspacePanel projects={[PROJECT]} />);
    await screen.findByText("还没有登记工作区。");

    await user.type(screen.getByLabelText("工作区名"), "第二个 WSL");
    await user.selectOptions(screen.getByLabelText("类型"), "wsl2");
    await user.type(
      screen.getByLabelText("根路径（目标原生绝对路径）"),
      "/home/researcher/other",
    );

    const submit = screen.getByRole("button", { name: "登记工作区" });
    expect(submit).toBeDisabled();

    await user.type(screen.getByLabelText("WSL 发行版"), "Ubuntu-26.04");
    expect(submit).toBeEnabled();
    await user.click(submit);

    expect(await screen.findByText("第二个 WSL")).toBeInTheDocument();
    await waitFor(() => {
      const create = calls.find(
        (call) => call.url === "/api/workspaces" && call.init.method === "POST",
      );
      expect(create).toBeDefined();
      expect(JSON.parse(String(create?.init.body))).toEqual({
        project_id: PROJECT.id,
        name: "第二个 WSL",
        kind: "wsl2",
        root: "/home/researcher/other",
        distro: "Ubuntu-26.04",
      });
    });
  });

  it("deletes a workspace only after confirmation", async () => {
    const confirm = vi.fn(() => true);
    vi.stubGlobal("confirm", confirm);
    const calls = installFetch((url, init) => {
      if (url === "/api/workspaces" && (init.method ?? "GET") === "GET") {
        return jsonResponse([WORKSPACE]);
      }
      if (url === `/api/workspaces/${WORKSPACE.id}` && init.method === "DELETE") {
        return jsonResponse(WORKSPACE);
      }
      return undefined;
    });
    const user = userEvent.setup();

    render(<WorkspacePanel projects={[PROJECT]} />);
    await screen.findByText("WSL 开发");

    await user.click(screen.getByRole("button", { name: "删除 WSL 开发" }));

    expect(confirm).toHaveBeenCalled();
    expect(await screen.findByText("还没有登记工作区。")).toBeInTheDocument();
    expect(
      calls.some(
        (call) => call.url.endsWith(WORKSPACE.id) && call.init.method === "DELETE",
      ),
    ).toBe(true);
  });

  it("shows create failures and keeps the form values", async () => {
    installFetch((url, init) => {
      if (url === "/api/workspaces" && (init.method ?? "GET") === "GET") {
        return jsonResponse([]);
      }
      if (url === "/api/workspaces" && init.method === "POST") {
        return jsonResponse({ detail: "工作区数量已达到上限 50。" }, 409);
      }
      return undefined;
    });
    const user = userEvent.setup();

    render(<WorkspacePanel projects={[PROJECT]} />);
    await screen.findByText("还没有登记工作区。");

    await user.type(screen.getByLabelText("工作区名"), "本机");
    await user.type(
      screen.getByLabelText("根路径（目标原生绝对路径）"),
      "F:\\linux\\Documents\\项目",
    );
    await user.click(screen.getByRole("button", { name: "登记工作区" }));

    expect(await screen.findByText("工作区数量已达到上限 50。")).toBeInTheDocument();
    expect(screen.getByLabelText("工作区名")).toHaveValue("本机");
  });
});
