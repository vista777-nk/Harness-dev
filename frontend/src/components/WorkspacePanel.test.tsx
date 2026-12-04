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

const SSH_WORKSPACE: Workspace = {
  id: "d".repeat(32),
  project_id: PROJECT.id,
  name: "SSH 实验",
  kind: "ssh_remote",
  root: "/srv/project",
  distro: "",
  ssh: {
    host: "lab.example",
    port: 2222,
    user: "researcher",
    known_hosts: "C:\\Users\\researcher\\.ssh\\known_hosts",
  },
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
    run: true,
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
    expect(screen.getByText(/探测、运行、Git可用/)).toBeInTheDocument();
    expect(screen.getByText(/读取、写入、进程、桌面未开放/)).toBeInTheDocument();
    expect(
      calls.some((call) => call.url.endsWith("/probe") && call.init.method === "POST"),
    ).toBe(true);
  });

  it("does not claim the root is missing when an SSH probe fails", async () => {
    const failedProbe: WorkspaceProbe = {
      ...PROBE,
      workspace_id: SSH_WORKSPACE.id,
      kind: "ssh_remote",
      reachable: false,
      root_exists: false,
      os: "",
      arch: "",
      distro: "",
      shell: "",
      python: "",
      git: "",
      error_type: "ssh_auth_failed",
      error_detail: "researcher@lab.example: Permission denied (publickey).",
      capabilities: {
        probe: false,
        run: false,
        read: false,
        write: false,
        git: false,
        process: false,
        desktop: false,
      },
    };
    installFetch((url, init) => {
      if (url === "/api/workspaces" && (init.method ?? "GET") === "GET") {
        return jsonResponse([SSH_WORKSPACE]);
      }
      if (
        url === `/api/workspaces/${SSH_WORKSPACE.id}/probe` &&
        init.method === "POST"
      ) {
        return jsonResponse(failedProbe);
      }
      return undefined;
    });
    const user = userEvent.setup();

    render(<WorkspacePanel projects={[PROJECT]} />);

    expect(await screen.findByText("SSH 实验")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "探测 SSH 实验" }));

    expect(await screen.findByText("不可达")).toBeInTheDocument();
    expect(screen.getByText("未知")).toBeInTheDocument();
    expect(screen.queryByText("不存在")).not.toBeInTheDocument();
    expect(screen.getByText("ssh_auth_failed")).toBeInTheDocument();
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

  it("registers an SSH workspace with explicit connection fields", async () => {
    const created: Workspace = {
      ...SSH_WORKSPACE,
      id: "e".repeat(32),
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

    await user.type(screen.getByLabelText("工作区名"), "SSH 实验");
    await user.selectOptions(screen.getByLabelText("类型"), "ssh_remote");
    await user.type(
      screen.getByLabelText("根路径（目标原生绝对路径）"),
      "/srv/project",
    );
    await user.type(
      screen.getByLabelText("SSH host（可填 ~/.ssh/config 别名）"),
      "lab.example",
    );
    await user.clear(screen.getByLabelText("SSH 端口"));
    await user.type(screen.getByLabelText("SSH 端口"), "2222");
    await user.type(screen.getByLabelText("SSH 用户"), "researcher");
    await user.type(
      screen.getByLabelText("known_hosts（本机绝对路径）"),
      "C:\\Users\\researcher\\.ssh\\known_hosts",
    );

    const submit = screen.getByRole("button", { name: "登记工作区" });
    expect(submit).toBeEnabled();
    await user.click(submit);

    expect(await screen.findByText("SSH 实验")).toBeInTheDocument();
    await waitFor(() => {
      const create = calls.find(
        (call) => call.url === "/api/workspaces" && call.init.method === "POST",
      );
      expect(create).toBeDefined();
      expect(JSON.parse(String(create?.init.body))).toEqual({
        project_id: PROJECT.id,
        name: "SSH 实验",
        kind: "ssh_remote",
        root: "/srv/project",
        distro: "",
        ssh: {
          host: "lab.example",
          port: 2222,
          user: "researcher",
          known_hosts: "C:\\Users\\researcher\\.ssh\\known_hosts",
        },
      });
    });
  });

  it("fills a Windows workspace root from the native picker", async () => {
    installFetch((url, init) => {
      if (url === "/api/workspaces" && (init.method ?? "GET") === "GET") {
        return jsonResponse([]);
      }
      if (
        url === "/api/system/pick-directory" &&
        init.method === "POST"
      ) {
        return jsonResponse({
          path: "F:\\linux\\Documents\\实验",
          cancelled: false,
        });
      }
      return undefined;
    });
    const user = userEvent.setup();

    render(<WorkspacePanel projects={[PROJECT]} />);

    await user.click(screen.getByRole("button", { name: "浏览…" }));

    expect(
      screen.getByPlaceholderText("例如：F:\\linux\\Documents\\实验"),
    ).toHaveValue("F:\\linux\\Documents\\实验");
    expect(screen.getByPlaceholderText("例如：本机主目录")).toHaveValue("实验");

    await user.selectOptions(screen.getByLabelText("类型"), "wsl2");
    expect(
      screen.queryByRole("button", { name: "浏览…" }),
    ).not.toBeInTheDocument();
  });

  it("lists and reads SSH files only after explicit confirmation", async () => {
    const confirm = vi.fn(() => true);
    vi.stubGlobal("confirm", confirm);
    const calls = installFetch((url, init) => {
      if (url === "/api/workspaces" && (init.method ?? "GET") === "GET") {
        return jsonResponse([SSH_WORKSPACE]);
      }
      if (
        url === `/api/workspaces/${SSH_WORKSPACE.id}/files/list` &&
        init.method === "POST"
      ) {
        return jsonResponse({
          workspace_id: SSH_WORKSPACE.id,
          path: "/srv/project",
          entries: [
            {
              name: "data.txt",
              path: "/srv/project/data.txt",
              kind: "file",
              size: 5,
            },
          ],
          truncated: false,
          checked_at: "2026-12-04T10:00:00.000+00:00",
        });
      }
      if (
        url === `/api/workspaces/${SSH_WORKSPACE.id}/files/read` &&
        init.method === "POST"
      ) {
        return jsonResponse({
          workspace_id: SSH_WORKSPACE.id,
          path: "/srv/project/data.txt",
          size: 5,
          sha256: "a".repeat(64),
          content: "hello",
          checked_at: "2026-12-04T10:00:00.000+00:00",
        });
      }
      return undefined;
    });
    const user = userEvent.setup();

    render(<WorkspacePanel projects={[PROJECT]} />);
    await screen.findByText("SSH 实验");
    expect(screen.getByText(/lab\.example:2222/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "浏览 SSH 实验" }));
    await user.click(screen.getByRole("button", { name: "读取目录" }));

    expect(await screen.findByText("data.txt")).toBeInTheDocument();
    expect(confirm).toHaveBeenCalledTimes(1);
    await user.click(screen.getByRole("button", { name: "data.txt" }));

    expect(await screen.findByText("hello")).toBeInTheDocument();
    expect(confirm).toHaveBeenCalledTimes(2);

    const listCall = calls.find((call) => call.url.endsWith("/files/list"));
    expect(listCall).toBeDefined();
    expect(JSON.parse(String(listCall?.init.body))).toEqual({
      path: ".",
      authorize: true,
    });
    const readCall = calls.find((call) => call.url.endsWith("/files/read"));
    expect(readCall).toBeDefined();
    expect(JSON.parse(String(readCall?.init.body))).toEqual({
      path: "/srv/project/data.txt",
      authorize: true,
    });
  });
});
