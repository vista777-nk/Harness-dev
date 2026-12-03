import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { Checkpoint, Run } from "../types";
import { CheckpointPanel } from "./CheckpointPanel";

const RUN: Run = {
  id: "run-1",
  title: "长任务",
  project: "demo",
  model: null,
  workspace_id: "",
  metadata: {},
  status: "interrupted",
  created_at: "2026-11-29T00:00:00.000+00:00",
  updated_at: "2026-11-29T00:00:00.000+00:00",
};

const CHECKPOINT: Checkpoint = {
  id: "a".repeat(32),
  run_id: RUN.id,
  seq: 4,
  created_at: "2026-11-29T00:01:00.000+00:00",
  label: "训练中断点",
  note: "第 8 轮之后",
  external_state: "not_running",
};

describe("CheckpointPanel", () => {
  it("records a checkpoint with an explicit external state", async () => {
    const onCreate = vi.fn().mockResolvedValue(true);
    const user = userEvent.setup();
    render(
      <CheckpointPanel
        run={RUN}
        checkpoints={[]}
        invalidSeqs={[]}
        onCreate={onCreate}
        onResume={vi.fn()}
      />,
    );

    await user.type(screen.getByLabelText("检查点名称"), "数据预处理完成");
    await user.type(
      screen.getByLabelText("备注（参数、产物路径或下一步）"),
      "train/ 已写入",
    );
    await user.selectOptions(
      screen.getByLabelText("记录时的外部状态"),
      "completed",
    );
    await user.click(screen.getByRole("button", { name: "记录检查点" }));

    expect(onCreate).toHaveBeenCalledWith({
      label: "数据预处理完成",
      note: "train/ 已写入",
      external_state: "completed",
    });
  });

  it("requires a verified external state and note before resuming", async () => {
    const onResume = vi.fn().mockResolvedValue(true);
    const user = userEvent.setup();
    render(
      <CheckpointPanel
        run={RUN}
        checkpoints={[CHECKPOINT]}
        invalidSeqs={[]}
        onCreate={vi.fn()}
        onResume={onResume}
      />,
    );

    expect(screen.getByText(/后台重启检测到这条任务中断过/)).toBeInTheDocument();
    const resumeButton = screen.getByRole("button", {
      name: "确认核实并恢复",
    });
    expect(resumeButton).toBeDisabled();

    await user.type(
      screen.getByLabelText("核实依据（必填，写入事件日志）"),
      "进程 4242 已退出；metrics.csv 已写完",
    );
    await user.click(
      screen.getByLabelText(/我确认已核实外部进程与产物/),
    );
    expect(resumeButton).toBeEnabled();

    await user.click(resumeButton);

    expect(onResume).toHaveBeenCalledWith({
      checkpoint_id: CHECKPOINT.id,
      external_state: "not_running",
      note: "进程 4242 已退出；metrics.csv 已写完",
    });
  });

  it("shows malformed checkpoint events instead of hiding them", () => {
    render(
      <CheckpointPanel
        run={RUN}
        checkpoints={[]}
        invalidSeqs={[7, 9]}
        onCreate={vi.fn()}
        onResume={vi.fn()}
      />,
    );

    expect(
      screen.getByText(/有 2 条检查点事件无法解析/),
    ).toBeInTheDocument();
    expect(screen.getByText(/7、#9/)).toBeInTheDocument();
  });
});
