import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { PolicyPanel } from "./PolicyPanel";
import type { EgressDecision, PolicySummary } from "../types";

const SUMMARY: PolicySummary = {
  path: "C:/Users/example/AppData/Local/Harness/policies.toml",
  exists: true,
  default_decision: "deny",
  fingerprint: "abc123def456",
  projects: [
    {
      project: "BITONE - dev",
      mode: "local_only",
      allowed_models: [],
      allowed_data: [],
      authorized_by: "",
      authorized_at: "",
      notes: "内部资料",
    },
    {
      project: "University studies/机器学习/实验作业2",
      mode: "cloud_allowed",
      allowed_models: ["deepseek-chat"],
      allowed_data: ["metadata", "metrics"],
      authorized_by: "owner",
      authorized_at: "2026-11-29",
      notes: "",
    },
  ],
  issues: [],
};

const BLOCKED: EgressDecision = {
  allowed: false,
  project: "BITONE - dev",
  model: "deepseek-chat",
  data_classes: ["metadata"],
  mode: "local_only",
  reasons: ["local_only"],
  detail: "项目 'BITONE - dev' 为仅本地模式，禁止云模型出机。",
  policy_fingerprint: "abc123def456",
};

describe("PolicyPanel", () => {
  it("shows configured boundaries and a blocked preflight", async () => {
    const onCheck = vi.fn().mockResolvedValue(BLOCKED);
    const user = userEvent.setup();

    render(
      <PolicyPanel
        summary={SUMMARY}
        loading={false}
        error={null}
        onRefresh={vi.fn()}
        onCheck={onCheck}
      />,
    );

    expect(screen.getByText("BITONE - dev")).toBeInTheDocument();
    expect(screen.getByText("仅本地")).toBeInTheDocument();
    expect(screen.getByText("允许云")).toBeInTheDocument();
    expect(screen.getByText(/deepseek-chat/)).toBeInTheDocument();
    expect(screen.getByText(/运行元数据、指标/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "检查出机" }));

    await waitFor(() =>
      expect(onCheck).toHaveBeenCalledWith({
        project: "BITONE - dev",
        model: "deepseek-chat",
        data_classes: ["metadata"],
      }),
    );
    expect(await screen.findByText("拒绝出机")).toBeInTheDocument();
    expect(
      screen.getByText("项目 'BITONE - dev' 为仅本地模式，禁止云模型出机。"),
    ).toBeInTheDocument();
  });

  it("shows parse errors and an allowed decision fingerprint", async () => {
    const allowed: EgressDecision = {
      allowed: true,
      project: "University studies/机器学习/实验作业2",
      model: "deepseek-chat",
      data_classes: ["metadata"],
      mode: "cloud_allowed",
      reasons: [],
      detail: "",
      policy_fingerprint: "abc123def456",
    };
    const onCheck = vi.fn().mockResolvedValue(allowed);
    const user = userEvent.setup();

    render(
      <PolicyPanel
        summary={{
          ...SUMMARY,
          issues: [{ project: "x", message: "未知字段：extra" }],
        }}
        loading={false}
        error={null}
        onRefresh={vi.fn()}
        onCheck={onCheck}
      />,
    );

    expect(screen.getByText(/未知字段：extra/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "检查出机" }));

    expect(await screen.findByText("允许出机")).toBeInTheDocument();
    expect(
      screen.getByText("策略指纹 sha256:abc123def456"),
    ).toBeInTheDocument();
  });
});
