import { useCallback, useEffect, useState, type FormEvent } from "react";

import { api } from "../api";
import { formatTime } from "../lib/format";
import type {
  Project,
  Workspace,
  WorkspaceCapabilities,
  WorkspaceKind,
  WorkspaceProbe,
} from "../types";

interface Props {
  projects: Project[];
  onChanged?: () => void;
}

type SupportedKind = Extract<WorkspaceKind, "windows_local" | "wsl2">;

const KIND_LABELS: Record<WorkspaceKind, string> = {
  windows_local: "Windows 本机",
  wsl2: "WSL2",
  ssh_remote: "SSH 远端",
};

const CAPABILITY_LABELS: Array<[keyof WorkspaceCapabilities, string]> = [
  ["probe", "探测"],
  ["run", "运行"],
  ["read", "读取"],
  ["write", "写入"],
  ["git", "Git"],
  ["process", "进程"],
  ["desktop", "桌面"],
];

function messageOf(caught: unknown): string {
  return caught instanceof Error ? caught.message : String(caught);
}

function capabilityText(capabilities: WorkspaceCapabilities): string {
  const enabled = CAPABILITY_LABELS.filter(([key]) => capabilities[key]).map(
    ([, label]) => label,
  );
  const disabled = CAPABILITY_LABELS.filter(([key]) => !capabilities[key]).map(
    ([, label]) => label,
  );
  const parts: string[] = [];
  if (enabled.length) parts.push(`${enabled.join("、")}可用`);
  if (disabled.length) parts.push(`${disabled.join("、")}未开放`);
  return parts.join("；");
}

export function WorkspacePanel({ projects, onChanged }: Props) {
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [probing, setProbing] = useState<string | null>(null);
  const [probes, setProbes] = useState<Record<string, WorkspaceProbe>>({});
  const [projectId, setProjectId] = useState("");
  const [name, setName] = useState("");
  const [kind, setKind] = useState<SupportedKind>("windows_local");
  const [root, setRoot] = useState("");
  const [distro, setDistro] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setWorkspaces(await api.listWorkspaces());
    } catch (caught) {
      setError(messageOf(caught));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (!projectId && projects.length) {
      setProjectId(projects[0].id);
    }
  }, [projectId, projects]);

  function projectName(id: string): string {
    return projects.find((project) => project.id === id)?.name ?? id;
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!projectId || !name.trim() || !root.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const created = await api.createWorkspace({
        project_id: projectId,
        name: name.trim(),
        kind,
        root: root.trim(),
        distro: kind === "wsl2" ? distro.trim() : "",
      });
      setWorkspaces((current) => [...current, created]);
      setName("");
      setRoot("");
      setDistro("");
      onChanged?.();
    } catch (caught) {
      setError(messageOf(caught));
    } finally {
      setBusy(false);
    }
  }

  async function handleProbe(workspace: Workspace) {
    setProbing(workspace.id);
    setError(null);
    try {
      const result = await api.probeWorkspace(workspace.id);
      setProbes((current) => ({ ...current, [workspace.id]: result }));
    } catch (caught) {
      setError(messageOf(caught));
    } finally {
      setProbing(null);
    }
  }

  async function handleDelete(workspace: Workspace) {
    const confirmed = window.confirm(
      `删除工作区“${workspace.name}”？只移除登记，不删除目标目录或其中文件。`,
    );
    if (!confirmed) return;
    setBusy(true);
    setError(null);
    try {
      await api.deleteWorkspace(workspace.id);
      setWorkspaces((current) =>
        current.filter((item) => item.id !== workspace.id),
      );
      setProbes((current) => {
        const next = { ...current };
        delete next[workspace.id];
        return next;
      });
      onChanged?.();
    } catch (caught) {
      setError(messageOf(caught));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="workspaces-heading" className="workspace-section">
      <div className="section-head">
        <h2 id="workspaces-heading">工作区</h2>
        <button
          type="button"
          className="ghost compact"
          onClick={() => void load()}
          disabled={loading}
        >
          刷新
        </button>
      </div>

      <p className="hint">
        工作区是执行位置登记，与项目一对多。绑定工作区的任务会按目标根运行
        显式命令；Windows 本机与 WSL2 已开放运行，文件读写、进程与桌面操作
        尚未开放，SSH 工作区留到后续阶段。
      </p>

      {error ? (
        <p className="inline-error" role="alert">
          {error}
        </p>
      ) : null}

      {loading ? (
        <p className="muted">正在读取工作区登记…</p>
      ) : workspaces.length === 0 ? (
        <p className="muted">还没有登记工作区。</p>
      ) : (
        <ul className="project-list workspace-list" aria-label="已登记工作区">
          {workspaces.map((workspace) => {
            const probe = probes[workspace.id];
            return (
              <li key={workspace.id}>
                <div className="workspace-name-row">
                  <span className="project-name">{workspace.name}</span>
                  <span className="workspace-kind">
                    {KIND_LABELS[workspace.kind]}
                  </span>
                </div>
                <div className="project-root mono" title={workspace.root}>
                  {workspace.root}
                </div>
                <div className="project-tools">
                  项目：{projectName(workspace.project_id)}
                  {workspace.distro ? ` · 发行版：${workspace.distro}` : ""}
                </div>
                <div className="workspace-actions">
                  <button
                    type="button"
                    className="ghost compact"
                    aria-label={`探测 ${workspace.name}`}
                    onClick={() => void handleProbe(workspace)}
                    disabled={probing !== null || busy}
                  >
                    {probing === workspace.id ? "探测中…" : "探测"}
                  </button>
                  <button
                    type="button"
                    className="danger compact"
                    aria-label={`删除 ${workspace.name}`}
                    onClick={() => void handleDelete(workspace)}
                    disabled={busy || probing !== null}
                  >
                    删除
                  </button>
                </div>
                {probe ? (
                  <div className="workspace-probe">
                    <div className="workspace-probe-head">
                      <span
                        className={`badge ${probe.reachable ? "succeeded" : "failed"}`}
                      >
                        {probe.reachable ? "可达" : "不可达"}
                      </span>
                      <span className="mono">
                        {probe.error_type || "ok"}
                      </span>
                      <span className="muted">
                        {formatTime(probe.checked_at)}
                      </span>
                    </div>
                    <dl className="workspace-probe-grid">
                      {probe.os || probe.arch ? (
                        <>
                          <dt>系统</dt>
                          <dd>
                            {probe.os} {probe.arch}
                          </dd>
                        </>
                      ) : null}
                      {probe.distro ? (
                        <>
                          <dt>发行版</dt>
                          <dd>{probe.distro}</dd>
                        </>
                      ) : null}
                      {probe.shell ? (
                        <>
                          <dt>Shell</dt>
                          <dd className="mono">{probe.shell}</dd>
                        </>
                      ) : null}
                      {probe.python ? (
                        <>
                          <dt>Python</dt>
                          <dd>{probe.python}</dd>
                        </>
                      ) : null}
                      {probe.git ? (
                        <>
                          <dt>Git</dt>
                          <dd>{probe.git}</dd>
                        </>
                      ) : null}
                      <dt>根路径</dt>
                      <dd>{probe.root_exists ? "存在" : "不存在"}</dd>
                    </dl>
                    {probe.error_detail ? (
                      <p className="inline-error">{probe.error_detail}</p>
                    ) : null}
                    <p className="workspace-caps">
                      能力：{capabilityText(probe.capabilities)}
                    </p>
                  </div>
                ) : null}
              </li>
            );
          })}
        </ul>
      )}

      <form className="stack project-form" onSubmit={handleSubmit}>
        {projects.length === 0 ? (
          <p className="muted">先在“项目”标签登记项目根，再添加工作区。</p>
        ) : null}
        <label>
          所属项目
          <select
            value={projectId}
            onChange={(event) => setProjectId(event.target.value)}
            required
            disabled={busy || projects.length === 0}
          >
            {projects.map((project) => (
              <option key={project.id} value={project.id}>
                {project.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          工作区名
          <input
            value={name}
            onChange={(event) => setName(event.target.value)}
            required
            maxLength={100}
            disabled={busy}
            autoComplete="off"
            placeholder="例如：本机主目录"
          />
        </label>
        <label>
          类型
          <select
            value={kind}
            onChange={(event) =>
              setKind(event.target.value as SupportedKind)
            }
            disabled={busy}
          >
            <option value="windows_local">Windows 本机</option>
            <option value="wsl2">WSL2</option>
          </select>
        </label>
        <label>
          根路径（目标原生绝对路径）
          <input
            value={root}
            onChange={(event) => setRoot(event.target.value)}
            required
            maxLength={1000}
            disabled={busy}
            autoComplete="off"
            placeholder={
              kind === "wsl2"
                ? "例如：/home/researcher/project"
                : "例如：F:\\linux\\Documents\\实验"
            }
          />
        </label>
        {kind === "wsl2" ? (
          <label>
            WSL 发行版
            <input
              value={distro}
              onChange={(event) => setDistro(event.target.value)}
              required
              maxLength={100}
              disabled={busy}
              autoComplete="off"
              placeholder="例如：Ubuntu-26.04"
            />
          </label>
        ) : null}
        <button
          type="submit"
          className="ghost"
          disabled={
            busy ||
            !projectId ||
            !name.trim() ||
            !root.trim() ||
            (kind === "wsl2" && !distro.trim())
          }
        >
          {busy ? "登记中…" : "登记工作区"}
        </button>
      </form>
    </section>
  );
}
