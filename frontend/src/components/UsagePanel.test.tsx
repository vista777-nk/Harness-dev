import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { UsagePanel } from "./UsagePanel";
import type { UsageBucket, UsageLedger } from "../types";

function bucket(overrides: Partial<UsageBucket> = {}): UsageBucket {
  return {
    key: "demo",
    label: "demo",
    calls: 3,
    known_usage_calls: 2,
    unknown_usage_calls: 1,
    prompt_tokens: 20,
    completion_tokens: 5,
    total_tokens: 25,
    failures: 0,
    unresolved: 0,
    latency_ms: 120,
    ...overrides,
  };
}

function ledger(overrides: Partial<UsageLedger> = {}): UsageLedger {
  return {
    generated_at: "2026-11-29T00:10:00.000+00:00",
    incomplete: false,
    scanned_runs: 1,
    run_limit: 100,
    truncated: false,
    calls: 3,
    known_usage_calls: 2,
    unknown_usage_calls: 1,
    failures: 0,
    unresolved: 0,
    prompt_tokens: 20,
    completion_tokens: 5,
    total_tokens: 25,
    latency_ms: 120,
    issues: [],
    entries: [],
    by_project: [bucket()],
    by_run: [bucket({ key: "run-1", label: "T-011" })],
    by_model: [bucket({ key: "deepseek-chat", label: "deepseek-chat" })],
    by_tool: [bucket({ key: "", label: "未归属工具" })],
    by_data_class: [bucket({ key: "code", label: "code" })],
    ...overrides,
  };
}

describe("UsagePanel", () => {
  it("shows the empty and loading states", () => {
    const { rerender } = render(
      <UsagePanel usage={null} loading={false} error={null} />,
    );
    expect(screen.getByText(/还没有台账/)).toBeInTheDocument();

    rerender(<UsagePanel usage={null} loading error={null} />);
    expect(screen.getByText(/正在汇总/)).toBeInTheDocument();

    rerender(<UsagePanel usage={null} loading={false} error="读取失败" />);
    expect(screen.getByRole("alert")).toHaveTextContent("读取失败");
  });

  it("renders summary, incomplete warning, and buckets", () => {
    render(
      <UsagePanel
        usage={ledger({
          incomplete: true,
          issues: ["run-1 step 2 缺少用量"],
        })}
        loading={false}
        error={null}
      />,
    );

    expect(screen.getByRole("status")).toHaveTextContent(/不估算缺失 token/);
    expect(screen.getByText("调用 3")).toBeInTheDocument();
    expect(screen.getByText("未知 1")).toBeInTheDocument();
    expect(screen.getByText("token 25")).toBeInTheDocument();
    expect(screen.getByText("run-1 step 2 缺少用量")).toBeInTheDocument();
    expect(
      screen.getAllByRole("heading", { name: "按项目" }),
    ).toHaveLength(1);
    expect(screen.getByText("未归属工具")).toBeInTheDocument();
    expect(screen.getByText("deepseek-chat")).toBeInTheDocument();
    expect(screen.getAllByText("2/1")).toHaveLength(4);
  });

  it("shows unknown tokens without estimating them", () => {
    render(
      <UsagePanel
        usage={ledger({
          calls: 1,
          known_usage_calls: 0,
          unknown_usage_calls: 1,
          total_tokens: 0,
          by_project: [bucket({ known_usage_calls: 0, unknown_usage_calls: 1, total_tokens: 0 })],
        })}
        loading={false}
        error={null}
      />,
    );

    expect(screen.getByText("未知")).toBeInTheDocument();
    expect(screen.queryByText("0")).toBeNull();
  });
});
