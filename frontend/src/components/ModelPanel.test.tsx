import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { ModelPanel } from "./ModelPanel";
import type {
  Credential,
  ModelChatResult,
  ModelProbeResult,
  Run,
} from "../types";

const RUN: Run = {
  id: "a".repeat(32),
  title: "T-003 模型调用",
  project: "University studies/机器学习/实验作业2",
  model: "deepseek-chat",
  workspace_id: "",
  metadata: {},
  status: "created",
  created_at: "2026-11-29T00:00:00.000+00:00",
  updated_at: "2026-11-29T00:00:00.000+00:00",
};

const CREDENTIAL: Credential = {
  provider: "deepseek",
  profile: "default",
  display_name: "DeepSeek",
  masked: "****0003",
  fingerprint: "abc123def456",
  updated_at: "2026-11-29T00:00:00.000+00:00",
};

const PROBE: ModelProbeResult = {
  provider: "deepseek",
  base_url: "https://api.deepseek.com",
  models: ["deepseek-chat", "deepseek-reasoner"],
  latency_ms: 45,
};

const RESULT: ModelChatResult = {
  run_id: RUN.id,
  provider: "deepseek",
  profile: "default",
  model: "deepseek-chat",
  response_model: "deepseek-chat",
  request_id: "chatcmpl-t003",
  content: "SYNTHETIC_REPLY_TEXT",
  finish_reason: "stop",
  usage: { prompt_tokens: 11, completion_tokens: 4, total_tokens: 15 },
  latency_ms: 321,
  data_classes: ["prompt", "metadata"],
  policy_fingerprint: "abc123def456",
};

describe("ModelPanel", () => {
  it("requires a selected run and probes saved credentials", async () => {
    const onProbe = vi.fn().mockResolvedValue(PROBE);
    const onChat = vi.fn();
    const user = userEvent.setup();

    render(
      <ModelPanel
        run={null}
        credentials={[CREDENTIAL]}
        onProbe={onProbe}
        onChat={onChat}
      />,
    );

    expect(
      screen.getByText("先在左侧选择一个任务，才能发送真实调用。"),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "发送调用" })).toBeDisabled();

    await user.click(screen.getByRole("button", { name: "探测模型" }));

    await waitFor(() =>
      expect(onProbe).toHaveBeenCalledWith({
        provider: "deepseek",
        profile: "default",
      }),
    );
    expect(await screen.findByText("可用模型（2）")).toBeInTheDocument();
    expect(screen.getByText("deepseek-reasoner")).toBeInTheDocument();
    expect(screen.getByText(/45 ms/)).toBeInTheDocument();
    expect(onChat).not.toHaveBeenCalled();
  });

  it("sends the prompt and selected classes, then renders usage", async () => {
    const onProbe = vi.fn().mockResolvedValue(PROBE);
    const onChat = vi.fn().mockResolvedValue(RESULT);
    const user = userEvent.setup();

    render(
      <ModelPanel
        run={RUN}
        credentials={[CREDENTIAL]}
        onProbe={onProbe}
        onChat={onChat}
      />,
    );

    expect(screen.getByText(/University studies\/机器学习\/实验作业2/)).toBeInTheDocument();
    expect(screen.getByText(/已保存凭证：\*\*\*\*0003/)).toBeInTheDocument();

    const prompt = screen.getByLabelText("提示词");
    await user.clear(prompt);
    await user.type(prompt, "SYNTHETIC_PROMPT");
    await user.click(screen.getByLabelText("运行元数据"));
    await user.click(screen.getByRole("button", { name: "发送调用" }));

    await waitFor(() =>
      expect(onChat).toHaveBeenCalledWith(RUN.id, {
        provider: "deepseek",
        profile: "default",
        model: "deepseek-chat",
        prompt: "SYNTHETIC_PROMPT",
        data_classes: ["prompt", "metadata"],
        temperature: 0,
        max_tokens: 64,
      }),
    );

    expect(await screen.findByText("SYNTHETIC_REPLY_TEXT")).toBeInTheDocument();
    expect(screen.getByText(/15 tokens · 321 ms/)).toBeInTheDocument();
    expect(screen.getByText(/chatcmpl-t003/)).toBeInTheDocument();
  });

  it("shows a blocked policy error from the backend", async () => {
    const onChat = vi
      .fn()
      .mockRejectedValue(new Error("项目为仅本地模式，禁止云模型出机。"));
    const user = userEvent.setup();

    render(
      <ModelPanel
        run={RUN}
        credentials={[CREDENTIAL]}
        onProbe={vi.fn()}
        onChat={onChat}
      />,
    );

    await user.click(screen.getByRole("button", { name: "发送调用" }));

    expect(
      await screen.findByText("项目为仅本地模式，禁止云模型出机。"),
    ).toBeInTheDocument();
    expect(screen.queryByText("SYNTHETIC_REPLY_TEXT")).not.toBeInTheDocument();
  });
});
