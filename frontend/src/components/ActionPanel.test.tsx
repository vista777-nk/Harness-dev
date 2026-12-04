import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { ActionView, Project, Run, Workspace } from "../types";
import { ActionPanel } from "./ActionPanel";

const RUN: Run = {
  id: "run-1",
  title: "实验作业2 · 基线复跑",
  project: "demo",
  model: null,
  workspace_id: "",
  metadata: {},
  status: "running",
  created_at: "2026-11-29T00:00:00.000+00:00",
  updated_at: "2026-11-29T00:00:00.000+00:00",
};

const PROJECT: Project = {
  id: "prj-1",
  name: "demo",
  root: "F:\\linux\\Documents\\demo",
  allowed_tools: ["run_command"],
  created_at: "2026-11-29T00:00:00.000+00:00",
  updated_at: "2026-11-29T00:00:00.000+00:00",
};

const DISABLED_PROJECT: Project = {
  ...PROJECT,
  id: "prj-2",
  name: "只读项目",
  allowed_tools: [],
};

const PENDING: ActionView = {
  id: "act-1",
  run_id: RUN.id,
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
  argv: ["python", "-m", "exp.verify_numbers"],
  path: "",
  resolved_path: "",
  resolved_executable: "C:\\Python313\\python.exe",
  cwd: ".",
  timeout_seconds: 300,
  expected_exit_code: 0,
  purpose: "复跑只读数值一致性检查",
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

const SUCCEEDED: ActionView = {
  ...PENDING,
  id: "act-2",
  status: "succeeded",
  approved_at: "2026-11-29T00:02:10.000+00:00",
  approval_note: "已核对路径与参数",
  started_at: "2026-11-29T00:02:11.000+00:00",
  finished_at: "2026-11-29T00:02:12.000+00:00",
  pid: 4242,
  exit_code: 0,
  duration_ms: 120,
  stdout_bytes: 5,
  stdout_truncated: false,
  stdout_artifact: {
    sha256: "a".repeat(64),
    size: 5,
    media_type: "text/plain",
    name: "stdout.txt",
  },
  stdout_preview: "OUT\n",
};

function baseProps() {
  return {
    run: RUN,
    projects: [PROJECT, DISABLED_PROJECT],
    workspaces: [] as Workspace[],
    actions: [] as ActionView[],
    loading: false,
    error: null as string | null,
    busy: false,
    onCreate: vi.fn().mockResolvedValue(true),
    onApprove: vi.fn().mockResolvedValue(true),
    onReject: vi.fn().mockResolvedValue(true),
    onCancel: vi.fn().mockResolvedValue(true),
    onExecute: vi.fn().mockResolvedValue(true),
    onRefresh: vi.fn(),
  };
}

describe("ActionPanel", () => {
  it("proposes an action without executing it", async () => {
    const props = baseProps();
    const user = userEvent.setup();
    render(<ActionPanel {...props} />);

    expect(screen.queryByRole("option", { name: "只读项目" })).toBeNull();

    await user.type(screen.getByLabelText("可执行文件"), "python");
    await user.type(
      screen.getByLabelText("参数（每行一个，不经 shell）"),
      "-m{enter}exp.verify_numbers",
    );
    await user.type(
      screen.getByLabelText("目的（写入事件日志）"),
      "复跑只读数值一致性检查",
    );
    await user.click(screen.getByRole("button", { name: "提议动作（不执行）" }));

    expect(props.onCreate).toHaveBeenCalledWith({
      project_id: PROJECT.id,
      tool: "run_command",
      argv: ["python", "-m", "exp.verify_numbers"],
      cwd: ".",
      timeout_seconds: 300,
      expected_exit_code: 0,
      purpose: "复跑只读数值一致性检查",
    });
    expect(props.onExecute).not.toHaveBeenCalled();
  });

  it("requires a decision note before approving a pending action", async () => {
    const props = baseProps();
    props.actions = [PENDING];
    const user = userEvent.setup();
    render(<ActionPanel {...props} />);

    expect(screen.getByText("待批准")).toBeInTheDocument();
    const approve = screen.getByRole("button", { name: "批准" });
    expect(approve).toBeDisabled();

    await user.type(
      screen.getByLabelText("审批/取消说明（批准、拒绝或取消时必填）"),
      "已核对路径与参数，允许执行",
    );
    expect(approve).toBeEnabled();
    await user.click(approve);

    expect(props.onApprove).toHaveBeenCalledWith(
      PENDING.id,
      "已核对路径与参数，允许执行",
    );
  });

  it("blocks execute when the run is not running", () => {
    const props = baseProps();
    props.run = { ...RUN, status: "created" };
    props.actions = [{ ...PENDING, status: "approved" }];
    render(<ActionPanel {...props} />);

    expect(screen.getByRole("button", { name: "执行" })).toBeDisabled();
  });

  it("shows the workspace target and unknown WSL stop result", () => {
    const workspace = {
      id: "c".repeat(32),
      project_id: PROJECT.id,
      name: "WSL 开发",
      kind: "wsl2" as const,
      root: "/home/researcher/project",
      distro: "Ubuntu-26.04",
      created_at: "2026-12-04T00:00:00.000+00:00",
      updated_at: "2026-12-04T00:00:00.000+00:00",
    };
    const props = baseProps();
    props.run = { ...RUN, workspace_id: workspace.id };
    props.workspaces = [workspace];
    props.actions = [
      {
        ...PENDING,
        workspace_id: workspace.id,
        workspace_name: workspace.name,
        target_kind: "wsl2",
        target_root: workspace.root,
        target_distro: workspace.distro,
        pid_scope: "wsl_bridge",
        stop_result: "unknown",
        status: "cancelled",
        error_detail: "已终止 wsl.exe 桥接；WSL 内进程可能仍在运行，停止结果未知。",
      },
    ];
    render(<ActionPanel {...props} />);

    expect(screen.getByText(/工作区 WSL 开发（WSL2）/)).toBeInTheDocument();
    expect(screen.getByText(/目标根 \/home\/researcher\/project/)).toBeInTheDocument();
    expect(screen.getByText(/会终止该动作的 WSL 进程组/)).toBeInTheDocument();
    expect(screen.getAllByText(/发行版 Ubuntu-26.04/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/停止结果未知/).length).toBeGreaterThan(0);
    expect(screen.getByText(/WSL 内进程可能残留/)).toBeInTheDocument();
  });

  it("shows a confirmed process-tree termination without claiming a sandbox", () => {
    const workspace = {
      id: "e".repeat(32),
      project_id: PROJECT.id,
      name: "本机项目",
      kind: "windows_local" as const,
      root: "F:\\ws",
      distro: "",
      created_at: "2026-12-04T00:00:00.000+00:00",
      updated_at: "2026-12-04T00:00:00.000+00:00",
    };
    const props = baseProps();
    props.run = { ...RUN, workspace_id: workspace.id };
    props.workspaces = [workspace];
    props.actions = [
      {
        ...PENDING,
        workspace_id: workspace.id,
        workspace_name: workspace.name,
        target_root: workspace.root,
        pid_scope: "windows_job",
        stop_result: "process_tree_terminated",
        status: "cancelled",
        error_detail: "测试取消，已确认终止整棵进程树。",
      },
    ];
    render(<ActionPanel {...props} />);

    expect(
      screen.getByText(/超时或取消会终止整棵进程树/),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/已确认终止该动作的进程树/),
    ).toBeInTheDocument();
    expect(screen.getByText(/这不是沙箱边界/)).toBeInTheDocument();
  });

  it("shows the SSH target and remote stop warning", () => {
    const workspace = {
      id: "d".repeat(32),
      project_id: PROJECT.id,
      name: "实验室 SSH",
      kind: "ssh_remote" as const,
      root: "/srv/project",
      distro: "",
      ssh: {
        host: "lab.example",
        port: 2222,
        user: "researcher",
        known_hosts: "C:\\Users\\researcher\\.ssh\\known_hosts",
      },
      created_at: "2026-12-04T00:00:00.000+00:00",
      updated_at: "2026-12-04T00:00:00.000+00:00",
    };
    const props = baseProps();
    props.run = { ...RUN, workspace_id: workspace.id };
    props.workspaces = [workspace];
    props.actions = [
      {
        ...PENDING,
        workspace_id: workspace.id,
        workspace_name: workspace.name,
        target_kind: "ssh_remote",
        target_root: workspace.root,
        target_distro: "",
        pid_scope: "ssh_client",
        stop_result: "unknown",
        status: "cancelled",
        error_detail: "已终止本机 ssh 客户端，远端进程可能仍在运行，停止结果未知。",
      },
    ];
    render(<ActionPanel {...props} />);

    expect(screen.getByText(/工作区 实验室 SSH（SSH 远端）/)).toBeInTheDocument();
    expect(screen.getByText(/远端没有沙箱/)).toBeInTheDocument();
    expect(screen.getByText(/不提供 TTY/)).toBeInTheDocument();
    expect(screen.getAllByText(/停止结果未知/).length).toBeGreaterThan(0);
    expect(
      screen.getAllByText(/远端进程可能仍在运行/).length,
    ).toBeGreaterThan(0);
  });

  it("shows terminal results, previews, and artifact links", () => {
    const props = baseProps();
    props.actions = [SUCCEEDED];
    render(<ActionPanel {...props} />);

    expect(screen.getByText("成功")).toBeInTheDocument();
    expect(
      screen.getByText(/退出码 0 · 耗时 120 毫秒/),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/^OUT$/, { selector: "pre" }),
    ).toBeInTheDocument();
    const link = screen.getByRole("link", { name: /stdout（5 字节）/ });
    expect(link).toHaveAttribute(
      "href",
      `/api/artifacts/${"a".repeat(64)}`,
    );
  });

  it("renders read-only file action path, preview, and artifact", () => {
    const props = baseProps();
    props.actions = [
      {
        ...SUCCEEDED,
        id: "act-file",
        tool: "read_file",
        argv: [],
        path: "notes/a.txt",
        resolved_path: "F:\\ws\\notes\\a.txt",
        file_artifact: {
          sha256: "b".repeat(64),
          size: 6,
          media_type: "text/plain",
          name: "action-act-file-file.txt",
        },
        file_size: 6,
        file_sha256: "b".repeat(64),
        file_preview: "hello\n",
        stdout_artifact: null,
        stdout_preview: "",
      },
    ];
    render(<ActionPanel {...props} />);

    expect(screen.getByText("读文件：notes/a.txt")).toBeInTheDocument();
    expect(screen.getByText(/文件 6 字节/)).toBeInTheDocument();
    expect(screen.getByText("hello", { selector: "pre" })).toBeInTheDocument();
    const link = screen.getByRole("link", { name: /文件内容（6 字节）/ });
    expect(link).toHaveAttribute(
      "href",
      `/api/artifacts/${"b".repeat(64)}`,
    );
  });

  it("marks grant-approved actions and leaves manual ones unmarked", () => {
    const props = baseProps();
    props.actions = [
      {
        ...SUCCEEDED,
        id: "act-grant",
        tool: "list_files",
        argv: [],
        path: ".",
        approval_source: "grant",
        grant_id: "grant-1",
      },
      SUCCEEDED,
    ];
    render(<ActionPanel {...props} />);

    expect(screen.getAllByText("授权自动")).toHaveLength(1);
  });
});
