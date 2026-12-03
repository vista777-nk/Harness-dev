import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { MemoryPanel } from "./MemoryPanel";
import type {
  MemorySearchResult,
  MemoryStatus,
  MemoryTimeline,
  ResumeSummary,
} from "../types";

const STATUS: MemoryStatus = {
  available: true,
  detail: "tokenizer=trigram",
  tokenizer: "trigram",
  docs: 3,
  runs_indexed: 1,
  events_indexed: 1,
  artifacts_indexed: 1,
  last_sync_at: "2026-12-04T10:00:00.000+00:00",
  sync_error: "",
  runs_truncated: false,
  workspace_id: "",
};

const TIMELINE: MemoryTimeline = {
  project: "",
  entries: [
    {
      run_id: "run-1",
      title: "实验作业2 · 基线复跑",
      project: "研究/实验作业2",
      status: "interrupted",
      model: "deepseek-flash",
      event_count: 4,
      created_at: "2026-12-04T09:00:00.000+00:00",
      updated_at: "2026-12-04T09:30:00.000+00:00",
      workspace_id: "",
    },
  ],
  indexed_at: "2026-12-04T10:00:00.000+00:00",
};

const SEARCH_RESULT: MemorySearchResult = {
  query: "实验作业",
  total: 1,
  hits: [
    {
      doc_id: "run:run-1",
      kind: "run",
      run_id: "run-1",
      project: "研究/实验作业2",
      title: "实验作业2 · 基线复跑",
      snippet: "项目：研究/实验作业2\n状态：interrupted",
      status: "interrupted",
      model: "deepseek-flash",
      created_at: "2026-12-04T09:00:00.000+00:00",
      updated_at: "2026-12-04T09:30:00.000+00:00",
      workspace_id: "",
      rank: -1.2,
    },
  ],
  indexed_at: "2026-12-04T10:00:00.000+00:00",
};

const SUMMARY: ResumeSummary = {
  run_id: "run-1",
  title: "实验作业2 · 基线复跑",
  project: "研究/实验作业2",
  model: "deepseek-flash",
  status: "interrupted",
  created_at: "2026-12-04T09:00:00.000+00:00",
  updated_at: "2026-12-04T09:30:00.000+00:00",
  event_count: 4,
  checkpoints: [
    {
      id: "c".repeat(32),
      seq: 3,
      label: "阶段完成",
      external_state: "completed",
      created_at: "2026-12-04T09:20:00.000+00:00",
    },
  ],
  latest_events: [
    {
      seq: 4,
      ts: "2026-12-04T09:30:00.000+00:00",
      type: "run.interrupted",
      summary: "后台重启标记中断",
    },
  ],
  artifacts: [],
  actions: [
    {
      action_id: "a".repeat(32),
      tool: "run_command",
      status: "succeeded",
      purpose: "运行数值校验",
      exit_code: 0,
    },
  ],
  recent_model_calls: [],
  next_steps: ["状态为已中断：先在检查点面板核实外部状态。", "本摘要由固定规则生成，未调用模型。"],
  generated_at: "2026-12-04T10:01:00.000+00:00",
  source: "deterministic_rules",
  model_calls_made: 0,
  workspace_id: "",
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

function defaultRoute(url: string, init: RequestInit): Response | undefined {
  const method = init.method ?? "GET";
  if (method === "GET" && url === "/api/memory/status") {
    return jsonResponse(STATUS);
  }
  if (method === "GET" && url.startsWith("/api/memory/timeline")) {
    return jsonResponse(TIMELINE);
  }
  if (method === "GET" && url.startsWith("/api/memory/search")) {
    return jsonResponse(SEARCH_RESULT);
  }
  if (method === "GET" && url === "/api/runs/run-1/resume-summary") {
    return jsonResponse(SUMMARY);
  }
  if (method === "POST" && url === "/api/memory/rebuild") {
    return jsonResponse({ ...STATUS, docs: 3, last_sync_at: "2026-12-04T10:05:00.000+00:00" });
  }
  return undefined;
}

beforeEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("MemoryPanel", () => {
  it("shows index status, searches, opens a run, and renders a resume summary", async () => {
    const calls = installFetch(defaultRoute);
    const onOpenRun = vi.fn();
    const user = userEvent.setup();

    render(<MemoryPanel onOpenRun={onOpenRun} />);

    expect(await screen.findByText(/已索引 3 项/)).toBeInTheDocument();
    expect(
      await screen.findByText("实验作业2 · 基线复跑"),
    ).toBeInTheDocument();

    await user.type(screen.getByLabelText("关键词"), "实验作业");
    await user.click(screen.getByRole("button", { name: "检索" }));

    expect(await screen.findByText(/检索结果 · 1/)).toBeInTheDocument();
    expect(
      calls.some((call) => call.url.includes("/api/memory/search?q=")),
    ).toBe(true);

    await user.click(screen.getByRole("button", { name: /实验作业2 · 基线复跑/ }));
    expect(onOpenRun).toHaveBeenCalledWith("run-1");

    await user.click(screen.getByRole("button", { name: "续跑摘要" }));
    expect(
      await screen.findByText(/状态为已中断/),
    ).toBeInTheDocument();
    expect(screen.getByText(/未调用模型/)).toBeInTheDocument();
    expect(screen.getByText(/阶段完成/)).toBeInTheDocument();
  });

  it("rebuilds the index only after confirmation", async () => {
    const calls = installFetch(defaultRoute);
    const confirm = vi.fn(() => true);
    vi.stubGlobal("confirm", confirm);
    const user = userEvent.setup();

    render(<MemoryPanel onOpenRun={() => undefined} />);
    await screen.findByText(/已索引 3 项/);

    await user.click(screen.getByRole("button", { name: "重建索引" }));

    await waitFor(() =>
      expect(
        calls.some(
          (call) =>
            call.init.method === "POST" && call.url === "/api/memory/rebuild",
        ),
      ).toBe(true),
    );
    expect(confirm).toHaveBeenCalled();
  });

  it("reports an unavailable index and disables rebuild", async () => {
    installFetch((url) => {
      if (url === "/api/memory/status") {
        return jsonResponse({
          ...STATUS,
          available: false,
          tokenizer: "",
          detail: "FTS5 trigram 不可用：测试",
        });
      }
      if (url.startsWith("/api/memory/timeline")) {
        return jsonResponse({ ...TIMELINE, entries: [] });
      }
      return undefined;
    });

    render(<MemoryPanel onOpenRun={() => undefined} />);

    expect(await screen.findByText(/检索不可用/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "重建索引" })).toBeDisabled();
  });

  it("shows search failures without losing the form", async () => {
    installFetch((url) => {
      if (url === "/api/memory/status") return jsonResponse(STATUS);
      if (url.startsWith("/api/memory/timeline")) return jsonResponse(TIMELINE);
      if (url.startsWith("/api/memory/search")) {
        return jsonResponse({ detail: "索引同步失败" }, 500);
      }
      return undefined;
    });
    const user = userEvent.setup();

    render(<MemoryPanel onOpenRun={() => undefined} />);
    await screen.findByText(/已索引 3 项/);

    await user.type(screen.getByLabelText("关键词"), "实验");
    await user.click(screen.getByRole("button", { name: "检索" }));

    expect(await screen.findByText("索引同步失败")).toBeInTheDocument();
    expect(screen.getByLabelText("关键词")).toHaveValue("实验");
  });
});
