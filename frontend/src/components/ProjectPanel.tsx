import { useState, type FormEvent } from "react";

import { api } from "../api";
import type { Project, ProjectCreateInput } from "../types";

function folderName(path: string): string {
  return path.split(/[\\/]/).filter(Boolean).pop() ?? "";
}

interface Props {
  projects: Project[];
  loading: boolean;
  error: string | null;
  busy: boolean;
  onCreate: (input: ProjectCreateInput) => Promise<boolean>;
  onRefresh: () => void;
}

export function ProjectPanel({
  projects,
  loading,
  error,
  busy,
  onCreate,
  onRefresh,
}: Props) {
  const [name, setName] = useState("");
  const [root, setRoot] = useState("");
  const [allowCommand, setAllowCommand] = useState(true);
  const [allowRead, setAllowRead] = useState(false);
  const [picking, setPicking] = useState(false);
  const [pickError, setPickError] = useState<string | null>(null);

  async function handleBrowse() {
    setPicking(true);
    setPickError(null);
    try {
      const result = await api.pickDirectory();
      if (result.cancelled) return;
      setRoot(result.path);
      if (!name.trim()) {
        setName(folderName(result.path).slice(0, 200));
      }
    } catch (caught) {
      setPickError(caught instanceof Error ? caught.message : String(caught));
    } finally {
      setPicking(false);
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!name.trim() || !root.trim()) return;
    const allowedTools: ProjectCreateInput["allowed_tools"] = [];
    if (allowCommand) allowedTools.push("run_command");
    if (allowRead) allowedTools.push("list_files", "read_file");
    const ok = await onCreate({
      name: name.trim(),
      root: root.trim(),
      allowed_tools: allowedTools,
    });
    if (ok) {
      setName("");
      setRoot("");
      setAllowCommand(true);
      setAllowRead(false);
    }
  }

  return (
    <section aria-labelledby="projects-heading">
      <div className="section-head">
        <h2 id="projects-heading">本机项目</h2>
        <button
          type="button"
          className="ghost compact"
          onClick={onRefresh}
          disabled={loading}
        >
          刷新
        </button>
      </div>

      <p className="hint">
        登记项目根只用于限定动作的 cwd 与相对可执行文件；它不是文件系统沙箱。
        项目必须显式启用所需工具；只读文件工具只允许在任务绑定的工作区内
        list/read，并默认拒绝密钥类文件名与 .git、.venv、node_modules、
        __pycache__。
      </p>

      {error ? (
        <p className="inline-error" role="alert">
          {error}
        </p>
      ) : null}
      {pickError ? (
        <p className="inline-error" role="alert">
          {pickError}
        </p>
      ) : null}

      {loading ? (
        <p className="muted">正在读取项目登记…</p>
      ) : projects.length === 0 ? (
        <p className="muted">还没有登记项目。</p>
      ) : (
        <ul className="project-list" aria-label="已登记项目">
          {projects.map((project) => (
            <li key={project.id}>
              <div className="project-name">{project.name}</div>
              <div className="project-root mono" title={project.root}>
                {project.root}
              </div>
              <div className="project-tools">
                {project.allowed_tools.length
                  ? project.allowed_tools.join("、")
                  : "未启用工具"}
              </div>
            </li>
          ))}
        </ul>
      )}

      <form className="stack project-form" onSubmit={handleSubmit}>
        <label>
          项目名
          <input
            value={name}
            onChange={(event) => setName(event.target.value)}
            required
            maxLength={200}
            placeholder="例如：实验作业2"
          />
        </label>
        <label>
          项目根（绝对路径）
          <div className="path-row">
            <input
              value={root}
              onChange={(event) => setRoot(event.target.value)}
              required
              maxLength={1000}
              placeholder="例如：F:\linux\Documents\实验"
              autoComplete="off"
            />
            <button
              type="button"
              className="ghost compact"
              onClick={() => void handleBrowse()}
              disabled={busy || picking}
            >
              {picking ? "选择中…" : "浏览…"}
            </button>
          </div>
        </label>
        <label className="check-line">
          <input
            type="checkbox"
            checked={allowCommand}
            onChange={(event) => setAllowCommand(event.target.checked)}
          />
          启用 <span className="mono">run_command</span>
        </label>
        <label className="check-line">
          <input
            type="checkbox"
            checked={allowRead}
            onChange={(event) => setAllowRead(event.target.checked)}
          />
          启用只读文件工具（<span className="mono">list_files</span>、
          <span className="mono">read_file</span>）
        </label>
        <button
          type="submit"
          className="ghost"
          disabled={busy || !name.trim() || !root.trim()}
        >
          {busy ? "登记中…" : "登记项目根"}
        </button>
      </form>
    </section>
  );
}
