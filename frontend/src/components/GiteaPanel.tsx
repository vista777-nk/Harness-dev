import { useState, type FormEvent } from "react";

import type {
  GiteaRepo,
  GiteaRepoDetail,
  GiteaStatus,
  GitWorkspaceCloneInput,
  GitWorkspaceSummary,
} from "../types";
import { Disclosure } from "./Disclosure";

interface Props {
  status: GiteaStatus | null;
  repos: GiteaRepo[];
  selected: GiteaRepoDetail | null;
  workspaces: GitWorkspaceSummary[];
  workspaceWarnings: string[];
  loading: boolean;
  detailLoading: boolean;
  cloneBusy: boolean;
  error: string | null;
  onRefresh: () => void;
  onSelect: (repo: GiteaRepo) => void;
  onOpenCredentials: () => void;
  onClone: (
    repo: GiteaRepo,
    input: GitWorkspaceCloneInput,
  ) => Promise<boolean>;
  onOpenWorkspace: (projectId: string) => void;
}

function shortDate(value: string): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
  });
}

function statusState(status: GiteaStatus | null): {
  tone: string;
  label: string;
  detail: string;
} {
  if (!status) {
    return { tone: "wait", label: "尚未检测", detail: "点击刷新检查连接。" };
  }
  if (!status.configured) {
    return {
      tone: "bad",
      label: "未配置令牌",
      detail: status.detail,
    };
  }
  if (!status.reachable) {
    return {
      tone: "bad",
      label: "隧道未连接",
      detail: status.detail,
    };
  }
  if (!status.authenticated) {
    return {
      tone: "bad",
      label: "令牌被拒绝",
      detail: status.detail,
    };
  }
  return {
    tone: "ok",
    label: `已连接 · v${status.version}`,
    detail: status.user
      ? `@${status.user.login}${status.user.full_name ? ` · ${status.user.full_name}` : ""}`
      : status.base_url,
  };
}

function CloneForm({
  repo,
  busy,
  onClone,
}: {
  repo: GiteaRepo;
  busy: boolean;
  onClone: Props["onClone"];
}) {
  const [destination, setDestination] = useState("");
  const [projectName, setProjectName] = useState(repo.name);
  const [allowCommand, setAllowCommand] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!destination.trim() || !projectName.trim()) return;
    const ok = await onClone(repo, {
      destination: destination.trim(),
      project_name: projectName.trim(),
      allow_run_command: allowCommand,
    });
    if (ok) {
      setDestination("");
    }
  }

  return (
    <form className="stack gitea-clone" onSubmit={handleSubmit}>
      <div className="gitea-clone-head">
        <strong>克隆到本机</strong>
        <span className="muted">目标路径必须不存在</span>
      </div>
      <label>
        项目名
        <input
          value={projectName}
          onChange={(event) => setProjectName(event.target.value)}
          required
          maxLength={200}
        />
      </label>
      <label>
        完整目标目录（绝对路径）
        <input
          value={destination}
          onChange={(event) => setDestination(event.target.value)}
          required
          maxLength={2000}
          autoComplete="off"
          placeholder="例如：F:\\linux\\Documents\\pilot-sandbox"
        />
      </label>
      <p className="hint">
        父目录必须已存在；Harness 执行 <span className="mono">git clone</span>
        后登记为项目。令牌只注入本次 Git 子进程环境，不写入
        <span className="mono">.git/config</span>。
      </p>
      <label className="check-line">
        <input
          type="checkbox"
          checked={allowCommand}
          onChange={(event) => setAllowCommand(event.target.checked)}
        />
        启用 <span className="mono">run_command</span>
      </label>
      <button
        type="submit"
        className="ghost compact"
        disabled={busy || !destination.trim() || !projectName.trim()}
      >
        {busy ? "克隆中…" : `克隆 ${repo.full_name}`}
      </button>
    </form>
  );
}

export function GiteaPanel({
  status,
  repos,
  selected,
  workspaces,
  workspaceWarnings,
  loading,
  detailLoading,
  cloneBusy,
  error,
  onRefresh,
  onSelect,
  onOpenCredentials,
  onClone,
  onOpenWorkspace,
}: Props) {
  const state = statusState(status);
  const connected = Boolean(status?.authenticated);
  const selectedName = selected?.repo.full_name ?? "";

  return (
    <section className="gitea-section" aria-labelledby="gitea-heading">
      <div className="section-head">
        <h2 id="gitea-heading">Gitea 实验室仓库</h2>
        <button
          type="button"
          className="ghost compact"
          onClick={onRefresh}
          disabled={loading}
        >
          {loading ? "检测中" : "刷新"}
        </button>
      </div>
      <p className="hint">
        只访问本机回环转发 <span className="mono">127.0.0.1:13000</span>；
        SSH 隧道由你手动建立。令牌保存在操作系统凭证库，Harness
        只读取、不回传。
      </p>

      <div className={`gitea-status gitea-status-${state.tone}`} role="status">
        <span className={`dot dot-${state.tone}`} aria-hidden="true" />
        <div className="gitea-status-copy">
          <strong>{state.label}</strong>
          <span>{state.detail}</span>
        </div>
      </div>

      {!status?.configured ? (
        <button type="button" className="ghost compact" onClick={onOpenCredentials}>
          打开凭证面板，保存 gitea:lab
        </button>
      ) : null}

      {error ? (
        <p className="inline-error" role="alert">
          {error}
        </p>
      ) : null}

      <div className="gitea-local">
        <div className="gitea-list-head">
          <h3>本机工作区</h3>
          <span className="count-pill">{workspaces.length}</span>
        </div>
        {workspaceWarnings.map((warning) => (
          <p className="inline-warning" role="status" key={warning}>
            {warning}
          </p>
        ))}
        {workspaces.length === 0 ? (
          <p className="muted">
            还没有本机 Gitea 工作区。选择仓库后可在详情中克隆。
          </p>
        ) : (
          <ul className="gitea-workspaces" aria-label="本机 Gitea 工作区">
            {workspaces.map((workspace) => (
              <li key={workspace.project_id}>
                <div className="gitea-work">
                  <div className="gitea-work-head">
                    <strong>{workspace.project_name}</strong>
                    <span className="badge">{workspace.full_name}</span>
                  </div>
                  <div className="gitea-work-meta mono">
                    <span>{workspace.branch || "（无分支）"}</span>
                    {workspace.dirty ? (
                      <span className="warn-text">
                        {workspace.change_count} 项未提交
                      </span>
                    ) : (
                      <span className="ok-text">工作区干净</span>
                    )}
                    {workspace.ahead ? <span>↑{workspace.ahead}</span> : null}
                    {workspace.behind ? <span>↓{workspace.behind}</span> : null}
                  </div>
                  <div className="gitea-work-path mono" title={workspace.root}>
                    {workspace.root}
                  </div>
                  <button
                    type="button"
                    className="ghost compact"
                    onClick={() => onOpenWorkspace(workspace.project_id)}
                  >
                    打开代码工作区
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>

      {connected ? (
        <>
          <div className="gitea-list-head">
            <h3>仓库</h3>
            <span className="count-pill">{repos.length}</span>
          </div>
          {repos.length === 0 && !loading ? (
            <p className="muted">当前令牌没有可读取的仓库。</p>
          ) : (
            <ul className="gitea-repos" aria-label="Gitea 仓库列表">
              {repos.map((repo) => {
                const active = repo.full_name === selectedName;
                return (
                  <li key={repo.full_name}>
                    <button
                      type="button"
                      className={`gitea-repo${active ? " active" : ""}`}
                      onClick={() => onSelect(repo)}
                      aria-expanded={active}
                    >
                      <span className="gitea-repo-name">{repo.full_name}</span>
                      <span className="gitea-repo-meta">
                        {repo.private ? (
                          <span className="badge">私有</span>
                        ) : null}
                        <span className="mono">{repo.default_branch || "—"}</span>
                        {repo.updated_at ? (
                          <span>{shortDate(repo.updated_at)}</span>
                        ) : null}
                      </span>
                      {repo.description ? (
                        <span className="gitea-repo-desc">{repo.description}</span>
                      ) : null}
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
          {repos.length >= 50 ? (
            <p className="muted">最多显示 50 个最近更新的仓库。</p>
          ) : null}
        </>
      ) : null}

      {detailLoading ? (
        <p className="muted">正在读取 {selectedName} …</p>
      ) : selected ? (
        <div className="gitea-detail" aria-label={`仓库详情 ${selectedName}`}>
          <div className="gitea-detail-head">
            <div>
              <h3>{selected.repo.full_name}</h3>
              <p className="muted">
                {selected.repo.description || "无描述"}
              </p>
            </div>
            <span className="badge">{selected.repo.default_branch || "—"}</span>
          </div>

          {status?.configured ? (
            <CloneForm
              key={selected.repo.full_name}
              repo={selected.repo}
              busy={cloneBusy}
              onClone={onClone}
            />
          ) : null}

          <Disclosure title="分支" meta={`${selected.branches.length}`}>
            {selected.branches.length === 0 ? (
              <p className="muted">没有读取到分支。</p>
            ) : (
              <ul className="gitea-list">
                {selected.branches.map((branch) => (
                  <li key={branch.name}>
                    <div className="gitea-row">
                      <span className="mono">{branch.name}</span>
                      {branch.protected ? (
                        <span className="badge">保护</span>
                      ) : null}
                    </div>
                    {branch.message ? (
                      <p className="gitea-sub">{branch.message}</p>
                    ) : null}
                  </li>
                ))}
              </ul>
            )}
          </Disclosure>

          <Disclosure title="最近提交" meta={`${selected.commits.length}`}>
            {selected.commits.length === 0 ? (
              <p className="muted">没有读取到提交。</p>
            ) : (
              <ul className="gitea-list">
                {selected.commits.map((commit) => (
                  <li key={commit.sha}>
                    <div className="gitea-row">
                      <span className="mono">{commit.sha.slice(0, 8)}</span>
                      <span className="gitea-sub">
                        {commit.author}
                        {commit.date ? ` · ${shortDate(commit.date)}` : ""}
                      </span>
                    </div>
                    <p className="gitea-sub">{commit.message}</p>
                  </li>
                ))}
              </ul>
            )}
          </Disclosure>

          <Disclosure title="开放 PR" meta={`${selected.pulls.length}`}>
            {selected.pulls.length === 0 ? (
              <p className="muted">没有开放的 PR。</p>
            ) : (
              <ul className="gitea-list">
                {selected.pulls.map((pull) => (
                  <li key={pull.number}>
                    <div className="gitea-row">
                      <span className="gitea-title">
                        #{pull.number} {pull.title}
                      </span>
                    </div>
                    <p className="gitea-sub">
                      {pull.user}
                      {pull.head && pull.base
                        ? ` · ${pull.head} → ${pull.base}`
                        : ""}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </Disclosure>

          <Disclosure title="开放 Issue" meta={`${selected.issues.length}`}>
            {selected.issues.length === 0 ? (
              <p className="muted">没有开放的 Issue。</p>
            ) : (
              <ul className="gitea-list">
                {selected.issues.map((issue) => (
                  <li key={issue.number}>
                    <div className="gitea-row">
                      <span className="gitea-title">
                        #{issue.number} {issue.title}
                      </span>
                    </div>
                    <p className="gitea-sub">{issue.user}</p>
                  </li>
                ))}
              </ul>
            )}
          </Disclosure>
        </div>
      ) : null}
    </section>
  );
}
