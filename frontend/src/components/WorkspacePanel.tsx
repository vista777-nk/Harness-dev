import { useCallback, useEffect, useState, type FormEvent } from "react";

import { api } from "../api";
import { formatTime } from "../lib/format";
import type {
  Project,
  Workspace,
  WorkspaceCapabilities,
  WorkspaceDirectoryListing,
  WorkspaceFileContent,
  WorkspaceKind,
  WorkspaceProbe,
} from "../types";

interface Props {
  projects: Project[];
  onChanged?: () => void;
}

type SupportedKind = WorkspaceKind;

const FILE_KIND_LABELS: Record<string, string> = {
  directory: "目录",
  file: "文件",
  symlink: "符号链接",
  other: "其他",
};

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

function folderName(path: string): string {
  return path.split(/[\\/]/).filter(Boolean).pop() ?? "";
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

function rootStateText(probe: WorkspaceProbe): string {
  if (probe.root_exists) return "存在";
  if (probe.reachable || probe.error_type === "workspace_root_not_found") {
    return "不存在";
  }
  return "未知";
}

export function WorkspacePanel({ projects, onChanged }: Props) {
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [pickingRoot, setPickingRoot] = useState(false);
  const [probing, setProbing] = useState<string | null>(null);
  const [probes, setProbes] = useState<Record<string, WorkspaceProbe>>({});
  const [projectId, setProjectId] = useState("");
  const [name, setName] = useState("");
  const [kind, setKind] = useState<SupportedKind>("windows_local");
  const [root, setRoot] = useState("");
  const [distro, setDistro] = useState("");
  const [sshHost, setSshHost] = useState("");
  const [sshPort, setSshPort] = useState("22");
  const [sshUser, setSshUser] = useState("");
  const [knownHosts, setKnownHosts] = useState("");
  const [browseId, setBrowseId] = useState<string | null>(null);
  const [browsePath, setBrowsePath] = useState(".");
  const [listing, setListing] = useState<WorkspaceDirectoryListing | null>(
    null,
  );
  const [fileContent, setFileContent] =
    useState<WorkspaceFileContent | null>(null);
  const [fileBusy, setFileBusy] = useState(false);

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
        ...(kind === "ssh_remote"
          ? {
              ssh: {
                host: sshHost.trim(),
                port: Number(sshPort),
                user: sshUser.trim(),
                known_hosts: knownHosts.trim(),
              },
            }
          : {}),
      });
      setWorkspaces((current) => [...current, created]);
      setName("");
      setRoot("");
      setDistro("");
      setSshHost("");
      setSshPort("22");
      setSshUser("");
      setKnownHosts("");
      onChanged?.();
    } catch (caught) {
      setError(messageOf(caught));
    } finally {
      setBusy(false);
    }
  }

  async function handleBrowseRoot() {
    setPickingRoot(true);
    setError(null);
    try {
      const result = await api.pickDirectory();
      if (result.cancelled) return;
      setRoot(result.path);
      if (!name.trim()) {
        setName(folderName(result.path).slice(0, 100));
      }
    } catch (caught) {
      setError(messageOf(caught));
    } finally {
      setPickingRoot(false);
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

  function sshLabel(workspace: Workspace): string {
    const target = workspace.ssh;
    return target
      ? `${target.user}@${target.host}:${target.port}`
      : "SSH 配置缺失";
  }

  function formatSize(size?: number | null): string {
    if (size === null || size === undefined) return "";
    if (size < 1024) return `${size} B`;
    if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KiB`;
    return `${(size / 1024 / 1024).toFixed(1)} MiB`;
  }

  async function handleList(workspace: Workspace, path: string) {
    const confirmed = window.confirm(
      `授权读取 SSH 目录？\n目标：${sshLabel(workspace)}\n根：${workspace.root}\n路径：${path}\n本次只请求远端目录列表；每次操作都要单独确认。`,
    );
    if (!confirmed) return;
    setFileBusy(true);
    setError(null);
    try {
      const result = await api.listWorkspaceFiles(workspace.id, {
        path,
        authorize: true,
      });
      setListing(result);
      setBrowsePath(path);
      setFileContent(null);
    } catch (caught) {
      setError(messageOf(caught));
    } finally {
      setFileBusy(false);
    }
  }

  async function handleRead(workspace: Workspace, path: string) {
    const confirmed = window.confirm(
      `授权读取 SSH 文件？\n目标：${sshLabel(workspace)}\n根：${workspace.root}\n文件：${path}\n首版只读取不超过 256 KiB 的 UTF-8 文本；每次操作都要单独确认。`,
    );
    if (!confirmed) return;
    setFileBusy(true);
    setError(null);
    try {
      const result = await api.readWorkspaceFile(workspace.id, {
        path,
        authorize: true,
      });
      setFileContent(result);
    } catch (caught) {
      setError(messageOf(caught));
    } finally {
      setFileBusy(false);
    }
  }

  function handleOpenBrowser(workspace: Workspace) {
    setBrowseId(workspace.id);
    setBrowsePath(".");
    setListing(null);
    setFileContent(null);
    setError(null);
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
      if (browseId === workspace.id) {
        setBrowseId(null);
        setListing(null);
        setFileContent(null);
        setBrowsePath(".");
      }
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
        工作区是执行位置登记，与项目一对多。Windows 本机、WSL2 与 SSH 工作区
        都可运行显式命令；SSH 命令经系统 OpenSSH 执行，每次仍须逐次批准，
        超时或取消只终止本机 ssh 客户端、远端进程可能残留。SSH 文件仍只支持
        SFTP 只读探测与浏览，每次目录列表或文件读取都要单独授权并审计；
        SSH 写入、常驻进程与桌面操作尚未开放。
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
                  {workspace.kind === "ssh_remote"
                    ? ` · ${sshLabel(workspace)}`
                    : ""}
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
                  {workspace.kind === "ssh_remote" ? (
                    <button
                      type="button"
                      className="ghost compact"
                      aria-label={`浏览 ${workspace.name}`}
                      onClick={() => handleOpenBrowser(workspace)}
                      disabled={busy || probing !== null}
                    >
                      浏览文件
                    </button>
                  ) : null}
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
                      <dd>{rootStateText(probe)}</dd>
                    </dl>
                    {probe.error_detail ? (
                      <p className="inline-error">{probe.error_detail}</p>
                    ) : null}
                    <p className="workspace-caps">
                      能力：{capabilityText(probe.capabilities)}
                    </p>
                  </div>
                ) : null}
                {workspace.kind === "ssh_remote" &&
                browseId === workspace.id ? (
                  <div className="workspace-files">
                    <div className="workspace-files-head">
                      <strong>SFTP 只读</strong>
                      <span className="muted mono">
                        {sshLabel(workspace)}:{workspace.root}
                      </span>
                    </div>
                    <div className="workspace-files-path">
                      <label>
                        远端路径
                        <input
                          value={browsePath}
                          onChange={(event) =>
                            setBrowsePath(event.target.value)
                          }
                          disabled={fileBusy}
                          autoComplete="off"
                          placeholder="相对于根，例如 . 或 data/raw"
                        />
                      </label>
                      <button
                        type="button"
                        className="ghost compact"
                        onClick={() =>
                          void handleList(
                            workspace,
                            browsePath.trim() || ".",
                          )
                        }
                        disabled={fileBusy}
                      >
                        {fileBusy ? "读取中…" : "读取目录"}
                      </button>
                    </div>
                    {listing ? (
                      <div className="workspace-listing">
                        <div className="workspace-listing-head">
                          <span className="mono">{listing.path}</span>
                          <button
                            type="button"
                            className="ghost compact"
                            onClick={() =>
                              void handleList(
                                workspace,
                                listing.path === workspace.root
                                  ? workspace.root
                                  : listing.path.replace(/\/[^/]*$/, "") || "/",
                              )
                            }
                            disabled={
                              fileBusy || listing.path === workspace.root
                            }
                          >
                            上一级
                          </button>
                        </div>
                        {listing.entries.length === 0 ? (
                          <p className="muted">目录为空。</p>
                        ) : (
                          <ul className="workspace-file-list">
                            {listing.entries.map((entry) => (
                              <li key={entry.path}>
                                <button
                                  type="button"
                                  className="linkish"
                                  disabled={fileBusy || entry.kind === "other"}
                                  onClick={() =>
                                    entry.kind === "directory"
                                      ? void handleList(
                                          workspace,
                                          entry.path,
                                        )
                                      : void handleRead(
                                          workspace,
                                          entry.path,
                                        )
                                  }
                                >
                                  {entry.name}
                                </button>
                                <span className="muted">
                                  {FILE_KIND_LABELS[entry.kind] ?? entry.kind}
                                  {formatSize(entry.size)
                                    ? ` · ${formatSize(entry.size)}`
                                    : ""}
                                </span>
                              </li>
                            ))}
                          </ul>
                        )}
                        {listing.truncated ? (
                          <p className="muted">
                            仅显示前 200 项；请缩小路径后再读取。
                          </p>
                        ) : null}
                      </div>
                    ) : null}
                    {fileContent ? (
                      <div className="workspace-file-preview">
                        <div className="workspace-listing-head">
                          <span className="mono">{fileContent.path}</span>
                          <span className="muted">
                            {formatSize(fileContent.size)} · sha256{" "}
                            {fileContent.sha256.slice(0, 12)}…
                          </span>
                        </div>
                        <pre>{fileContent.content}</pre>
                      </div>
                    ) : null}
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
            <option value="ssh_remote">SSH 远端</option>
          </select>
        </label>
        <label>
          根路径（目标原生绝对路径）
          {kind === "windows_local" ? (
            <div className="path-row">
              <input
                value={root}
                onChange={(event) => setRoot(event.target.value)}
                required
                maxLength={1000}
                disabled={busy}
                autoComplete="off"
                placeholder="例如：F:\linux\Documents\实验"
              />
              <button
                type="button"
                className="ghost compact"
                onClick={() => void handleBrowseRoot()}
                disabled={busy || pickingRoot}
              >
                {pickingRoot ? "选择中…" : "浏览…"}
              </button>
            </div>
          ) : (
            <input
              value={root}
              onChange={(event) => setRoot(event.target.value)}
              required
              maxLength={1000}
              disabled={busy}
              autoComplete="off"
              placeholder="例如：/home/researcher/project"
            />
          )}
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
        {kind === "ssh_remote" ? (
          <>
            <label>
              SSH host（可填 ~/.ssh/config 别名）
              <input
                value={sshHost}
                onChange={(event) => setSshHost(event.target.value)}
                required
                maxLength={255}
                disabled={busy}
                autoComplete="off"
                placeholder="例如：lab"
              />
            </label>
            <label>
              SSH 端口
              <input
                type="number"
                min={1}
                max={65535}
                value={sshPort}
                onChange={(event) => setSshPort(event.target.value)}
                required
                disabled={busy}
              />
            </label>
            <label>
              SSH 用户
              <input
                value={sshUser}
                onChange={(event) => setSshUser(event.target.value)}
                required
                maxLength={64}
                disabled={busy}
                autoComplete="off"
                placeholder="例如：researcher"
              />
            </label>
            <label>
              known_hosts（本机绝对路径）
              <input
                value={knownHosts}
                onChange={(event) => setKnownHosts(event.target.value)}
                required
                maxLength={1000}
                disabled={busy}
                autoComplete="off"
                placeholder="例如：C:\\Users\\you\\.ssh\\known_hosts"
              />
            </label>
            <p className="hint">
              Harness 不保存私钥或口令；只使用 ssh-agent 或默认密钥，严格校验
              主机密钥，未知主机或密钥变化会直接失败。
            </p>
          </>
        ) : null}
        <button
          type="submit"
          className="ghost"
          disabled={
            busy ||
            !projectId ||
            !name.trim() ||
            !root.trim() ||
            (kind === "wsl2" && !distro.trim()) ||
            (kind === "ssh_remote" &&
              (!sshHost.trim() ||
                !sshUser.trim() ||
                !knownHosts.trim() ||
                !Number.isInteger(Number(sshPort)) ||
                Number(sshPort) < 1 ||
                Number(sshPort) > 65535))
          }
        >
          {busy ? "登记中…" : "登记工作区"}
        </button>
      </form>
    </section>
  );
}
