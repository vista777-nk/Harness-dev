import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { Project, Workspace } from "../types";
import { CreateRunForm } from "./CreateRunForm";

const PROJECT: Project = {
  id: "a".repeat(32),
  name: "研究",
  root: "F:\\linux\\Documents\\研究",
  allowed_tools: ["run_command"],
  created_at: "2026-12-04T00:00:00.000+00:00",
  updated_at: "2026-12-04T00:00:00.000+00:00",
};

const WORKSPACE: Workspace = {
  id: "b".repeat(32),
  project_id: PROJECT.id,
  name: "WSL 开发",
  kind: "wsl2",
  root: "/home/researcher/project",
  distro: "Ubuntu-26.04",
  created_at: "2026-12-04T00:00:00.000+00:00",
  updated_at: "2026-12-04T00:00:00.000+00:00",
};

describe("CreateRunForm", () => {
  it("binds a run to a workspace and inherits its project", async () => {
    const onCreate = vi.fn().mockResolvedValue(true);
    const user = userEvent.setup();
    render(
      <CreateRunForm
        busy={false}
        projects={[PROJECT]}
        workspaces={[WORKSPACE]}
        onCreate={onCreate}
      />,
    );

    await user.selectOptions(screen.getByLabelText("工作区（可选）"), WORKSPACE.id);
    const projectInput = screen.getByLabelText("项目");
    expect(projectInput).toHaveValue(PROJECT.name);
    expect(projectInput).toBeDisabled();
    expect(
      screen.getByText(/项目由工作区“WSL 开发”继承/),
    ).toBeInTheDocument();

    await user.type(screen.getByLabelText("标题"), "WSL 基线复跑");
    await user.click(screen.getByRole("button", { name: "登记任务" }));

    expect(onCreate).toHaveBeenCalledWith({
      title: "WSL 基线复跑",
      project: null,
      model: null,
      workspace_id: WORKSPACE.id,
    });
  });

  it("keeps the unbound project-root flow", async () => {
    const onCreate = vi.fn().mockResolvedValue(true);
    const user = userEvent.setup();
    render(
      <CreateRunForm
        busy={false}
        projects={[PROJECT]}
        workspaces={[]}
        onCreate={onCreate}
      />,
    );

    await user.type(screen.getByLabelText("标题"), "本机实验");
    await user.type(screen.getByLabelText("项目"), PROJECT.name);
    await user.click(screen.getByRole("button", { name: "登记任务" }));

    expect(onCreate).toHaveBeenCalledWith({
      title: "本机实验",
      project: PROJECT.name,
      model: null,
    });
  });
});
