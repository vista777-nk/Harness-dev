import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { PolicyPanel } from "./PolicyPanel";
import type {
  EgressDecision,
  PolicyPreviewResult,
  PolicySaveResult,
  PolicySummary,
} from "../types";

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
        onPreview={vi.fn()}
        onSave={vi.fn()}
        onSaved={vi.fn()}
      />,
    );

    const policyList = within(screen.getByLabelText("项目策略"));
    expect(policyList.getByText("BITONE - dev")).toBeInTheDocument();
    expect(policyList.getByText("仅本地")).toBeInTheDocument();
    expect(policyList.getByText("允许云")).toBeInTheDocument();
    expect(policyList.getByText(/deepseek-chat/)).toBeInTheDocument();
    expect(policyList.getByText(/运行元数据、指标/)).toBeInTheDocument();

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
        onPreview={vi.fn()}
        onSave={vi.fn()}
        onSaved={vi.fn()}
      />,
    );

    expect(screen.getByText(/未知字段：extra/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "检查出机" }));

    expect(await screen.findByText("允许出机")).toBeInTheDocument();
    expect(
      screen.getByText("策略指纹 sha256:abc123def456"),
    ).toBeInTheDocument();
  });

  it("previews a new cloud policy and saves with the current fingerprint", async () => {
    const preview: PolicyPreviewResult = {
      valid: true,
      toml: '[projects."new-project"]\nmode = "cloud_allowed"\n',
      diff: "--- policies.toml（当前）\n+++ policies.toml（保存后）\n",
      issues: [],
      fingerprint: SUMMARY.fingerprint,
    };
    const saved: PolicySaveResult = {
      summary: {
        ...SUMMARY,
        fingerprint: "newfingerprint",
        projects: [
          ...SUMMARY.projects,
          {
            project: "new-project",
            mode: "cloud_allowed",
            allowed_models: ["deepseek-chat"],
            allowed_data: ["metadata"],
            authorized_by: "researcher",
            authorized_at: "2026-12-04",
            notes: "",
          },
        ],
      },
      backup: "policies.toml.20261204T120000Z.bak",
      diff: preview.diff,
    };
    const onPreview = vi.fn().mockResolvedValue(preview);
    const onSave = vi.fn().mockResolvedValue(saved);
    const onSaved = vi.fn();
    const user = userEvent.setup();

    render(
      <PolicyPanel
        summary={SUMMARY}
        loading={false}
        error={null}
        onRefresh={vi.fn()}
        onCheck={vi.fn()}
        onPreview={onPreview}
        onSave={onSave}
        onSaved={onSaved}
      />,
    );

    await user.click(screen.getByText("可视化编辑策略"));
    await user.type(screen.getByLabelText("项目名"), "new-project");
    await user.selectOptions(screen.getByLabelText("模式"), "cloud_allowed");
    await user.type(screen.getByLabelText("允许模型（逗号分隔）"), "deepseek-chat");
    fireEvent.change(screen.getByLabelText("授权日期"), {
      target: { value: "2026-12-04" },
    });
    await user.type(screen.getByLabelText("授权人"), "researcher");

    expect(screen.getByRole("button", { name: "确认保存" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "预览差异" }));

    await waitFor(() =>
      expect(onPreview).toHaveBeenCalledWith({
        project: "new-project",
        mode: "cloud_allowed",
        allowed_models: ["deepseek-chat"],
        allowed_data: ["metadata"],
        authorized_by: "researcher",
        authorized_at: "2026-12-04",
        notes: "",
      }),
    );
    expect(await screen.findByText(/policies.toml（保存后）/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "确认保存" }));

    await waitFor(() =>
      expect(onSave).toHaveBeenCalledWith({
        project: "new-project",
        mode: "cloud_allowed",
        allowed_models: ["deepseek-chat"],
        allowed_data: ["metadata"],
        authorized_by: "researcher",
        authorized_at: "2026-12-04",
        notes: "",
        expected_fingerprint: "abc123def456",
      }),
    );
    expect(onSaved).toHaveBeenCalledWith(saved.summary);
    expect(
      await screen.findByText(/旧文件已备份为 policies.toml.20261204T120000Z.bak/),
    ).toBeInTheDocument();
  });

  it("shows validation issues from preview and keeps save disabled", async () => {
    const onPreview = vi.fn().mockResolvedValue({
      valid: false,
      toml: "",
      diff: "",
      issues: ["allowed_models 至少需要一项"],
      fingerprint: SUMMARY.fingerprint,
    });
    const user = userEvent.setup();

    render(
      <PolicyPanel
        summary={SUMMARY}
        loading={false}
        error={null}
        onRefresh={vi.fn()}
        onCheck={vi.fn()}
        onPreview={onPreview}
        onSave={vi.fn()}
        onSaved={vi.fn()}
      />,
    );

    await user.click(screen.getByText("可视化编辑策略"));
    await user.type(screen.getByLabelText("项目名"), "broken");
    await user.selectOptions(screen.getByLabelText("模式"), "cloud_allowed");
    await user.click(screen.getByRole("button", { name: "预览差异" }));

    expect(
      await screen.findByText("allowed_models 至少需要一项"),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "确认保存" })).toBeDisabled();
  });

  it("loads an existing project into the editor", async () => {
    const user = userEvent.setup();

    render(
      <PolicyPanel
        summary={SUMMARY}
        loading={false}
        error={null}
        onRefresh={vi.fn()}
        onCheck={vi.fn()}
        onPreview={vi.fn()}
        onSave={vi.fn()}
        onSaved={vi.fn()}
      />,
    );

    await user.click(screen.getByText("可视化编辑策略"));
    await user.selectOptions(
      screen.getByLabelText("编辑已有项目"),
      "University studies/机器学习/实验作业2",
    );

    expect(screen.getByLabelText("项目名")).toHaveValue(
      "University studies/机器学习/实验作业2",
    );
    expect(screen.getByLabelText("模式")).toHaveValue("cloud_allowed");
    expect(screen.getByLabelText("允许模型（逗号分隔）")).toHaveValue(
      "deepseek-chat",
    );
    expect(screen.getByLabelText("授权人")).toHaveValue("owner");
  });
});
