import { useState, type FormEvent } from "react";

import type { Project, RunCreateInput, Workspace } from "../types";

interface Props {
  busy: boolean;
  projects: Project[];
  workspaces: Workspace[];
  onCreate: (input: RunCreateInput) => Promise<boolean>;
}

const KIND_LABELS: Record<string, string> = {
  windows_local: "Windows 本机",
  wsl2: "WSL2",
  ssh_remote: "SSH 远端",
};

export function CreateRunForm({
  busy,
  projects,
  workspaces,
  onCreate,
}: Props) {
  const [title, setTitle] = useState("");
  const [workspaceId, setWorkspaceId] = useState("");
  const [project, setProject] = useState("");
  const [model, setModel] = useState("");

  const commandProjects = projects.filter((item) =>
    item.allowed_tools.includes("run_command"),
  );
  const selectableWorkspaces = workspaces.filter((workspace) =>
    commandProjects.some((item) => item.id === workspace.project_id),
  );
  const selectedWorkspace = selectableWorkspaces.find(
    (workspace) => workspace.id === workspaceId,
  );

  function handleWorkspaceChange(value: string) {
    setWorkspaceId(value);
    if (!value) {
      setProject("");
      return;
    }
    const workspace = selectableWorkspaces.find((item) => item.id === value);
    const owner = commandProjects.find(
      (item) => item.id === workspace?.project_id,
    );
    setProject(owner?.name ?? "");
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmedTitle = title.trim();
    if (!trimmedTitle) return;

    const created = await onCreate({
      title: trimmedTitle,
      project: selectedWorkspace ? null : project.trim() || null,
      model: model.trim() || null,
      ...(workspaceId ? { workspace_id: workspaceId } : {}),
    });
    if (created) {
      setTitle("");
      setWorkspaceId("");
      setProject("");
      setModel("");
    }
  }

  return (
    <section aria-labelledby="create-run-heading">
      <h2 id="create-run-heading">新建任务</h2>
      <form className="stack" onSubmit={handleSubmit}>
        <label>
          标题
          <input
            name="title"
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            required
            maxLength={200}
            disabled={busy}
            autoComplete="off"
            placeholder="例如：实验作业2 · 基线复跑"
          />
        </label>
        <label>
          工作区（可选）
          <select
            name="workspace"
            value={workspaceId}
            onChange={(event) => handleWorkspaceChange(event.target.value)}
            disabled={busy || selectableWorkspaces.length === 0}
          >
            <option value="">不绑定（沿用项目根）</option>
            {selectableWorkspaces.map((workspace) => (
              <option key={workspace.id} value={workspace.id}>
                {workspace.name} · {KIND_LABELS[workspace.kind] ?? workspace.kind}
              </option>
            ))}
          </select>
        </label>
        <label>
          项目
          <input
            name="project"
            value={project}
            onChange={(event) => setProject(event.target.value)}
            maxLength={500}
            disabled={busy || Boolean(selectedWorkspace)}
            autoComplete="off"
            placeholder="例如：University studies/机器学习/实验作业2"
          />
        </label>
        {selectedWorkspace ? (
          <p className="hint">
            项目由工作区“{selectedWorkspace.name}”继承；动作将使用该工作区的
            目标根，而不是项目根。
          </p>
        ) : null}
        <label>
          模型
          <input
            name="model"
            value={model}
            onChange={(event) => setModel(event.target.value)}
            maxLength={200}
            disabled={busy}
            autoComplete="off"
            placeholder="例如：deepseek-chat（可留空）"
          />
        </label>
        <button type="submit" className="primary" disabled={busy || !title.trim()}>
          {busy ? "登记中…" : "登记任务"}
        </button>
      </form>
    </section>
  );
}
