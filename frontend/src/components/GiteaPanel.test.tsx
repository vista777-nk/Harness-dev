import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { GiteaPanel } from "./GiteaPanel";
import type { GiteaRepo, GiteaRepoDetail, GiteaStatus } from "../types";

const STATUS: GiteaStatus = {
  configured: true,
  base_url: "http://127.0.0.1:13000",
  provider: "gitea",
  profile: "lab",
  reachable: true,
  authenticated: true,
  version: "28.4.0",
  user: { login: "vista777-nk", full_name: "Lab Researcher" },
  detail: "",
  checked_at: "2026-12-02T12:00:00+00:00",
};

const REPO: GiteaRepo = {
  id: 17,
  owner: "RZTL",
  name: "pilot-sandbox",
  full_name: "RZTL/pilot-sandbox",
  private: true,
  description: "integration sandbox",
  default_branch: "main",
  html_url: "http://127.0.0.1:13000/RZTL/pilot-sandbox",
  updated_at: "2026-12-02T10:00:00+08:00",
};

const DETAIL: GiteaRepoDetail = {
  repo: REPO,
  branches: [
    {
      name: "main",
      protected: true,
      commit_id: "a".repeat(40),
      message: "protect main",
    },
  ],
  commits: [
    {
      sha: "b".repeat(40),
      message: "initial",
      author: "Chisato",
      date: "2026-12-01T09:00:00Z",
      html_url: "",
    },
  ],
  pulls: [
    {
      number: 3,
      title: "Add Gitea integration",
      state: "open",
      user: "vista777-nk",
      head: "feat/gitea",
      base: "main",
      updated_at: "2026-12-02T09:00:00Z",
      html_url: "",
    },
  ],
  issues: [
    {
      number: 8,
      title: "Document token scopes",
      state: "open",
      user: "chisato",
      updated_at: "2026-12-02T08:00:00Z",
      html_url: "",
    },
  ],
};

describe("GiteaPanel", () => {
  it("guides the user to the credential panel when no token is configured", async () => {
    const onOpenCredentials = vi.fn();
    const user = userEvent.setup();

    render(
      <GiteaPanel
        status={{ ...STATUS, configured: false, authenticated: false, detail: "尚未保存 Gitea 访问令牌。" }}
        repos={[]}
        selected={null}
        loading={false}
        detailLoading={false}
        error={null}
        onRefresh={vi.fn()}
        onSelect={vi.fn()}
        onOpenCredentials={onOpenCredentials}
      />,
    );

    expect(screen.getByText("未配置令牌")).toBeInTheDocument();
    await user.click(
      screen.getByRole("button", { name: "打开凭证面板，保存 gitea:lab" }),
    );
    expect(onOpenCredentials).toHaveBeenCalledTimes(1);
  });

  it("lists repositories and opens one for browsing", async () => {
    const onSelect = vi.fn();
    const user = userEvent.setup();

    render(
      <GiteaPanel
        status={STATUS}
        repos={[REPO]}
        selected={null}
        loading={false}
        detailLoading={false}
        error={null}
        onRefresh={vi.fn()}
        onSelect={onSelect}
        onOpenCredentials={vi.fn()}
      />,
    );

    expect(screen.getByText("已连接 · v28.4.0")).toBeInTheDocument();
    expect(screen.getByText("@vista777-nk · Lab Researcher")).toBeInTheDocument();
    await user.click(
      screen.getByRole("button", { name: /RZTL\/pilot-sandbox/ }),
    );
    expect(onSelect).toHaveBeenCalledWith(REPO);
  });

  it("renders branches, commits, pull requests, and issues read-only", () => {
    render(
      <GiteaPanel
        status={STATUS}
        repos={[REPO]}
        selected={DETAIL}
        loading={false}
        detailLoading={false}
        error={null}
        onRefresh={vi.fn()}
        onSelect={vi.fn()}
        onOpenCredentials={vi.fn()}
      />,
    );

    expect(screen.getByText("分支")).toBeInTheDocument();
    expect(screen.getByText("保护")).toBeInTheDocument();
    expect(screen.getByText("initial")).toBeInTheDocument();
    expect(screen.getByText("#3 Add Gitea integration")).toBeInTheDocument();
    expect(screen.getByText("#8 Document token scopes")).toBeInTheDocument();
  });

  it("shows the tunnel failure detail", () => {
    render(
      <GiteaPanel
        status={{
          ...STATUS,
          reachable: false,
          authenticated: false,
          detail: "无法连接 http://127.0.0.1:13000。请先建立 SSH 本地转发。",
        }}
        repos={[]}
        selected={null}
        loading={false}
        detailLoading={false}
        error={null}
        onRefresh={vi.fn()}
        onSelect={vi.fn()}
        onOpenCredentials={vi.fn()}
      />,
    );

    expect(screen.getByText("隧道未连接")).toBeInTheDocument();
    expect(screen.getByText(/请先建立 SSH 本地转发/)).toBeInTheDocument();
  });
});
