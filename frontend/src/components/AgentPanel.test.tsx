import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { AgentPanel } from "./AgentPanel";
import type { ActionView, AgentLoopView, Run } from "../types";

const RUN: Run = {
  id: "run-1",
  title: "T-011 Agent 循环",
  project: "demo",
  model: "deepseek-chat",
  workspace_id: "",
  metadata: {},
  status: "running",
  created_at: "2026-11-29T00:00:00.000+00:00",
  updated_at: "2026-11-29T00:00:00.000+00:00",
};

const ACTION: ActionView = {
  id: "act-1",
  run_id: "run-1",
  project_id: "prj-1",
  project_name: "demo",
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

function loopView(overrides: Partial<AgentLoopView> = {}): AgentLoopView {
  return {
    id: "loop-1",
    run_id: "run-1",
    project_id: "prj-1",
    project_name: "demo",
    provider: "deepseek",
    profile: "default",
    model: "deepseek-chat",
    prompt: "检查项目根",
    data_classes: ["prompt"],
    allowed_tools: ["run_command"],
    temperature: null,
    max_tokens: 1024,
    max_steps: 4,
    max_total_tokens: 10_000,
    status: "waiting_action",
    steps: 1,
    tokens_used: 15,
    usage_unknown: false,
    messages: [
      { role: "system", content: "SYSTEM", tool_calls: [], tool_call_id: null },
      { role: "user", content: "检查项目根", tool_calls: [], tool_call_id: null },
      {
        role: "assistant",
        content: "",
        tool_calls: [
          { id: "call-1", name: "run_command", arguments: "{}" },
        ],
        tool_call_id: null,
      },
    ],
    action_ids: ["act-1"],
    last_action_id: "act-1",
    last_tool_call_id: "call-1",
    last_assistant_text: "",
    error_type: "",
    error_detail: "",
    created_at: "2026-11-29T00:01:00.000+00:00",
    updated_at: "2026-11-29T00:01:00.000+00:00",
    last_action: ACTION,
    ...overrides,
  };
}

describe("AgentPanel", () => {
  it("starts a loop with explicit budgets and prompt only", async () => {
    const onStart = vi.fn().mockResolvedValue(true);
    const user = userEvent.setup();

    render(
      <AgentPanel
        run={RUN}
        loop={null}
        actions={[]}
        loading={false}
        error={null}
        busy={false}
        onStart={onStart}
        onContinue={vi.fn()}
        onCancel={vi.fn()}
        onRefresh={vi.fn()}
      />,
    );

    await user.click(screen.getByRole("button", { name: "启动循环" }));

    expect(onStart).toHaveBeenCalledWith({
      provider: "deepseek",
      profile: "default",
      model: "deepseek-chat",
      prompt: expect.stringContaining("只读工具"),
      data_classes: ["prompt"],
      temperature: null,
      max_tokens: 1024,
      max_steps: 4,
      max_total_tokens: 10_000,
    });
  });

  it("blocks starting when the run is not running", () => {
    render(
      <AgentPanel
        run={{ ...RUN, status: "created" }}
        loop={null}
        actions={[]}
        loading={false}
        error={null}
        busy={false}
        onStart={vi.fn()}
        onContinue={vi.fn()}
        onCancel={vi.fn()}
        onRefresh={vi.fn()}
      />,
    );

    expect(screen.getByText(/任务当前不是运行中/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "启动循环" })).toBeDisabled();
  });

  it("keeps continue disabled until the proposed action is terminal", () => {
    const { rerender } = render(
      <AgentPanel
        run={RUN}
        loop={loopView()}
        actions={[ACTION]}
        loading={false}
        error={null}
        busy={false}
        onStart={vi.fn()}
        onContinue={vi.fn()}
        onCancel={vi.fn()}
        onRefresh={vi.fn()}
      />,
    );

    expect(screen.getByText(/在下方「本机动作」面板批准/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "继续循环" })).toBeDisabled();
    expect(screen.queryByRole("button", { name: "启动循环" })).toBeNull();

    const succeeded: ActionView = {
      ...ACTION,
      status: "succeeded",
      exit_code: 0,
    };
    rerender(
      <AgentPanel
        run={RUN}
        loop={loopView()}
        actions={[succeeded]}
        loading={false}
        error={null}
        busy={false}
        onStart={vi.fn()}
        onContinue={vi.fn()}
        onCancel={vi.fn()}
        onRefresh={vi.fn()}
      />,
    );
    expect(screen.getByRole("button", { name: "继续循环" })).toBeEnabled();
  });

  it("matches the proposed action even when the loop snapshot is stale", () => {
    render(
      <AgentPanel
        run={RUN}
        loop={loopView({ last_action: null })}
        actions={[{ ...ACTION, status: "running" }]}
        loading={false}
        error={null}
        busy={false}
        onStart={vi.fn()}
        onContinue={vi.fn()}
        onCancel={vi.fn()}
        onRefresh={vi.fn()}
      />,
    );

    expect(screen.getByRole("button", { name: "继续循环" })).toBeDisabled();
    expect(screen.getByText(/等待动作结束/)).toBeInTheDocument();
  });

  it("renders the bounded tool result and sends continue", async () => {
    const onContinue = vi.fn().mockResolvedValue(true);
    const user = userEvent.setup();
    const loop = loopView({
      messages: [
        ...loopView().messages,
        {
          role: "tool",
          content: JSON.stringify({
            action_id: "act-1",
            status: "succeeded",
            exit_code: 0,
            stdout_bytes: 4,
            stderr_bytes: 0,
            stdout: "ZYXW",
            stderr: "",
          }),
          tool_calls: [],
          tool_call_id: "call-1",
        },
      ],
    });

    render(
      <AgentPanel
        run={RUN}
        loop={loop}
        actions={[{ ...ACTION, status: "succeeded" }]}
        loading={false}
        error={null}
        busy={false}
        onStart={vi.fn()}
        onContinue={onContinue}
        onCancel={vi.fn()}
        onRefresh={vi.fn()}
      />,
    );

    expect(screen.getByText("ZYXW")).toBeInTheDocument();
    expect(screen.getByText("成功")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "继续循环" }));
    expect(onContinue).toHaveBeenCalledTimes(1);
  });

  it("requires a note before cancelling and shows the loop error", () => {
    render(
      <AgentPanel
        run={RUN}
        loop={loopView({
          status: "failed",
          error_type: "egress_blocked",
          error_detail: "数据出机被项目策略拒绝",
        })}
        actions={[]}
        loading={false}
        error="刷新失败"
        busy={false}
        onStart={vi.fn()}
        onContinue={vi.fn()}
        onCancel={vi.fn()}
        onRefresh={vi.fn()}
      />,
    );

    expect(screen.getByText("数据出机被项目策略拒绝")).toBeInTheDocument();
    expect(screen.getByText("刷新失败")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "开始新循环" })).toBeEnabled();
  });

  it("sends the cancel note only when provided", async () => {
    const onCancel = vi.fn().mockResolvedValue(true);
    const user = userEvent.setup();

    render(
      <AgentPanel
        run={RUN}
        loop={loopView()}
        actions={[ACTION]}
        loading={false}
        error={null}
        busy={false}
        onStart={vi.fn()}
        onContinue={vi.fn()}
        onCancel={onCancel}
        onRefresh={vi.fn()}
      />,
    );

    const cancelButton = screen.getByRole("button", { name: "取消循环" });
    expect(cancelButton).toBeDisabled();
    await user.type(
      screen.getByLabelText("取消循环说明（不改动已提议动作）"),
      "本轮先停",
    );
    expect(cancelButton).toBeEnabled();
    await user.click(cancelButton);
    expect(onCancel).toHaveBeenCalledWith("本轮先停");
  });
});
