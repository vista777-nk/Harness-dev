import { useCallback, useEffect, useState, type FormEvent } from "react";

import { api } from "../api";
import type {
  GiteaPullRequest,
  GitWorkspaceDiff,
  GitWorkspaceStatus,
  GitWriteContext,
} from "../types";

interface Props {
  projectId: string;
  onBack: () => void;
}

type Busy =
  | "fetch"
  | "pull"
  | "diff"
  | "branch"
  | "commit"
  | "push"
  | "pull-request"
  | null;

const KIND_LABELS: Record<string, string> = {
  tracked: "已跟踪",
  renamed: "重命名",
  unmerged: "冲突",
  untracked: "未跟踪",
  ignored: "已忽略",
  other: "其他",
  unknown: "未知",
};

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

function shortDate(value: string): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function CodeWorkspace({ projectId, onBack }: Props) {
  const [workspace, setWorkspace] = useState<GitWorkspaceStatus | null>(null);
  const [context, setContext] = useState<GitWriteContext | null>(null);
  const [diff, setDiff] = useState<GitWorkspaceDiff | null>(null);
  const [createdPull, setCreatedPull] = useState<GiteaPullRequest | null>(
    null,
  );
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<Busy>(null);
  const [error, setError] = useState<string | null>(null);
  const [contextError, setContextError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [output, setOutput] = useState("");
  const [outputTruncated, setOutputTruncated] = useState(false);
  const [branchName, setBranchName] = useState("");
  const [branchBase, setBranchBase] = useState("");
  const [commitMessage, setCommitMessage] = useState("");
  const [selectedPaths, setSelectedPaths] = useState<string[]>([]);
  const [pullTitle, setPullTitle] = useState("");
  const [pullBody, setPullBody] = useState("");
  const [pullBase, setPullBase] = useState("");

  const refreshContext = useCallback(async () => {
    try {
      const next = await api.getGitWriteContext(projectId);
      setContext(next);
      setContextError(null);
    } catch (caught) {
      setContext(null);
      setContextError(errorMessage(caught));
    }
  }, [projectId]);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    setCreatedPull(null);
    try {
      const next = await api.getGitWorkspace(projectId);
      setWorkspace(next);
      setDiff(null);
      setSelectedPaths([]);
      await refreshContext();
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setLoading(false);
    }
  }, [projectId, refreshContext]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (!context) return;
    setBranchBase((current) =>
      current && context.local_branches.includes(current)
        ? current
        : context.current_branch || context.local_branches[0] || "",
    );
    setPullBase((current) =>
      current && context.remote_branches.includes(current)
        ? current
        : context.default_branch || context.remote_branches[0] || "",
    );
  }, [context]);

  function applyWorkspace(next: GitWorkspaceStatus) {
    setWorkspace(next);
    setDiff(null);
    setSelectedPaths([]);
  }

  async function refreshAfterOperation(next: GitWorkspaceStatus) {
    applyWorkspace(next);
    await refreshContext();
  }

  async function run(kind: "fetch" | "pull") {
    if (kind === "pull") {
      const confirmed = window.confirm(
        "Pull 只允许快进合并。工作区有未提交变更时后台会拒绝；Harness 不会 stash、reset 或覆盖本地提交。继续？",
      );
      if (!confirmed) return;
    }
    setBusy(kind);
    setError(null);
    setNotice(null);
    setOutput("");
    setOutputTruncated(false);
    try {
      const result =
        kind === "fetch"
          ? await api.fetchGitWorkspace(projectId)
          : await api.pullGitWorkspace(projectId);
      applyWorkspace(result.workspace);
      setNotice(result.message);
      setOutput(result.output);
      setOutputTruncated(result.output_truncated);
      await refreshContext();
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusy(null);
    }
  }

  async function loadDiff() {
    setBusy("diff");
    setError(null);
    try {
      setDiff(await api.getGitWorkspaceDiff(projectId));
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusy(null);
    }
  }

  async function createBranch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!branchName.trim() || !branchBase) return;
    const confirmed = window.confirm(
      `从 ${branchBase} 创建并切换到 ${branchName.trim()}？当前工作区必须干净。`,
    );
    if (!confirmed) return;
    setBusy("branch");
    setError(null);
    setNotice(null);
    setOutput("");
    try {
      const result = await api.createGitBranch(projectId, {
        name: branchName.trim(),
        base: branchBase,
      });
      await refreshAfterOperation(result.workspace);
      setBranchName("");
      setNotice(result.message);
      setOutput(result.output);
      setOutputTruncated(result.output_truncated);
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusy(null);
    }
  }

  function togglePath(path: string) {
    setSelectedPaths((current) =>
      current.includes(path)
        ? current.filter((item) => item !== path)
        : [...current, path],
    );
  }

  function selectAllPaths() {
    setSelectedPaths(
      (workspace?.changes ?? [])
        .filter((change) => !["ignored", "unmerged"].includes(change.kind))
        .map((change) => change.path),
    );
  }

  async function commitChanges(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!commitMessage.trim() || selectedPaths.length === 0) return;
    const branch = context?.current_branch || workspace?.branch || "当前分支";
    const confirmed = window.confirm(
      `在 ${branch} 提交 ${selectedPaths.length} 个文件？提交作者来自本机 Git 配置，Harness 不会修改全局身份。`,
    );
    if (!confirmed) return;
    setBusy("commit");
    setError(null);
    setNotice(null);
    setOutput("");
    try {
      const result = await api.commitGitWorkspace(projectId, {
        message: commitMessage,
        paths: selectedPaths,
      });
      await refreshAfterOperation(result.workspace);
      setCommitMessage("");
      setNotice(result.message);
      setOutput(result.output);
      setOutputTruncated(result.output_truncated);
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusy(null);
    }
  }

  async function pushBranch() {
    const branch = context?.current_branch || workspace?.branch || "";
    if (!branch) return;
    const confirmed = window.confirm(
      `推送 ${workspace?.full_name ?? "仓库"} 的分支 ${branch}？只推送当前分支，不使用 force，不推送标签。`,
    );
    if (!confirmed) return;
    setBusy("push");
    setError(null);
    setNotice(null);
    setOutput("");
    try {
      const result = await api.pushGitWorkspace(projectId, { confirm: true });
      await refreshAfterOperation(result.workspace);
      setNotice(result.message);
      setOutput(result.output);
      setOutputTruncated(result.output_truncated);
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusy(null);
    }
  }

  async function createPullRequest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!pullTitle.trim() || !pullBase) return;
    const confirmed = window.confirm(
      `在 ${workspace?.full_name ?? "仓库"} 创建 PR：${pullBase} ← ${
        context?.current_branch || workspace?.branch || "当前分支"
      }？不会自动合并、批准或删除分支。`,
    );
    if (!confirmed) return;
    setBusy("pull-request");
    setError(null);
    setNotice(null);
    try {
      const result = await api.createGitPullRequest(projectId, {
        title: pullTitle,
        body: pullBody,
        base: pullBase,
        confirm: true,
      });
      setCreatedPull(result.pull);
      setNotice(result.message);
      setPullTitle("");
      setPullBody("");
      await refreshContext();
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusy(null);
    }
  }

  const branch = workspace?.branch || "（无分支）";
  const upstream = workspace?.upstream || "未设置 upstream";
  const currentBranch = context?.current_branch || workspace?.branch || "";
  const protectedBranch = Boolean(context?.branch_protected);
  const identityReady = Boolean(
    context?.identity_name && context.identity_email,
  );
  const remoteBases = (context?.remote_branches ?? []).filter(
    (name) => name !== currentBranch,
  );

  return (
    <main className="code-workspace" aria-label="Gitea 代码工作区">
      <header className="code-workspace-head">
        <div className="code-workspace-title">
          <p className="eyebrow">GIT WORKSPACE</p>
          <h1>{workspace?.full_name || "代码工作区"}</h1>
          <p className="mono muted">{workspace?.root || "正在读取工作区…"}</p>
        </div>
        <div className="code-workspace-actions">
          <button type="button" className="ghost compact" onClick={onBack}>
            ← 返回工作台
          </button>
          <button
            type="button"
            className="ghost compact"
            onClick={() => void load()}
            disabled={loading || busy !== null}
          >
            {loading ? "读取中…" : "刷新"}
          </button>
        </div>
      </header>

      {error ? (
        <p className="inline-error" role="alert">
          {error}
        </p>
      ) : null}
      {notice ? (
        <p className="inline-success" role="status">
          {notice}
        </p>
      ) : null}
      {contextError ? (
        <p className="inline-warning" role="status">
          无法读取分支保护与身份信息，写操作暂不可用：{contextError}
        </p>
      ) : null}

      {loading && !workspace ? (
        <div className="center-state code-loading">
          <span className="spinner" aria-hidden="true" />
          <p>正在读取 Git 状态…</p>
        </div>
      ) : workspace ? (
        <>
          <section className="code-summary" aria-label="工作区状态">
            <div>
              <span>分支</span>
              <strong className="mono">{branch}</strong>
            </div>
            <div>
              <span>跟踪</span>
              <strong className="mono">{upstream}</strong>
            </div>
            <div>
              <span>同步</span>
              <strong className="mono">
                ↑{workspace.ahead} ↓{workspace.behind}
              </strong>
            </div>
            <div>
              <span>变更</span>
              <strong className="mono">
                {workspace.dirty ? `${workspace.change_count} 项` : "无"}
              </strong>
            </div>
            <div className="code-summary-commit">
              <span>最近提交</span>
              <strong className="mono">
                {workspace.last_commit || "—"}{" "}
                {workspace.last_commit_subject || ""}
              </strong>
              <small className="muted">
                {workspace.last_commit_author}
                {workspace.last_commit_at
                  ? ` · ${shortDate(workspace.last_commit_at)}`
                  : ""}
              </small>
            </div>
          </section>

          {context ? (
            <section className="code-write-meta" aria-label="写操作上下文">
              <span>
                默认分支 <strong className="mono">{context.default_branch || "—"}</strong>
              </span>
              <span>
                远端分支{" "}
                <strong className="mono">
                  {context.branch_on_remote ? "已推送" : "尚未推送"}
                </strong>
              </span>
              <span>
                保护{" "}
                <strong className={protectedBranch ? "warn-text" : "ok-text"}>
                  {protectedBranch ? "当前分支受保护" : "当前分支可写"}
                </strong>
              </span>
              <span>
                身份{" "}
                <strong className="mono">
                  {context.identity_name && context.identity_email
                    ? `${context.identity_name} <${context.identity_email}>`
                    : "未配置"}
                </strong>
              </span>
            </section>
          ) : null}

          <section className="code-actionbar" aria-label="Git 网络操作">
            <button
              type="button"
              className="ghost compact"
              onClick={() => void run("fetch")}
              disabled={busy !== null}
            >
              {busy === "fetch" ? "Fetch 中…" : "Fetch"}
            </button>
            <button
              type="button"
              className="ghost compact"
              onClick={() => void run("pull")}
              disabled={busy !== null}
            >
              {busy === "pull" ? "Pull 中…" : "Pull --ff-only"}
            </button>
            <span className="hint">
              拉取需要工作区干净；拒绝时会保留全部本地改动。
            </span>
          </section>

          {output ? (
            <details className="code-output">
              <summary>Git 输出{outputTruncated ? "（已截断）" : ""}</summary>
              <pre className="mono">{output}</pre>
            </details>
          ) : null}

          <section className="code-panel" aria-labelledby="changes-heading">
            <div className="code-panel-head">
              <h2 id="changes-heading">未提交变更</h2>
              <span className="count-pill">{workspace.change_count}</span>
            </div>
            {workspace.changes.length === 0 ? (
              <p className="ok-note">工作区干净，没有未提交变更。</p>
            ) : (
              <>
                <div className="code-select-actions">
                  <button
                    type="button"
                    className="ghost compact"
                    onClick={selectAllPaths}
                    disabled={busy !== null}
                  >
                    全选可提交文件
                  </button>
                  <button
                    type="button"
                    className="ghost compact"
                    onClick={() => setSelectedPaths([])}
                    disabled={busy !== null || selectedPaths.length === 0}
                  >
                    清空选择
                  </button>
                </div>
                <ul className="code-changes">
                  {workspace.changes.map((change) => (
                    <li key={`${change.code}:${change.path}`}>
                      <label className="code-change-select">
                        <input
                          type="checkbox"
                          checked={selectedPaths.includes(change.path)}
                          onChange={() => togglePath(change.path)}
                          disabled={
                            busy !== null ||
                            ["ignored", "unmerged"].includes(change.kind)
                          }
                          aria-label={`选择 ${change.path}`}
                        />
                        <span className="code-change-code mono">
                          {change.code}
                        </span>
                        <span className="code-change-path mono">
                          {change.path}
                        </span>
                        <span className="badge">
                          {KIND_LABELS[change.kind] ?? change.kind}
                        </span>
                      </label>
                    </li>
                  ))}
                </ul>
                {workspace.changes_truncated ? (
                  <p className="inline-warning">
                    变更列表已截断，只显示前 {workspace.changes.length} 项。
                  </p>
                ) : null}
              </>
            )}
            <pre className="code-diffstat mono">
              {workspace.diffstat || "没有文本 diffstat。"}
            </pre>
            {workspace.diffstat_truncated ? (
              <p className="inline-warning">diffstat 已截断。</p>
            ) : null}
          </section>

          <section className="code-panel" aria-labelledby="diff-heading">
            <div className="code-panel-head">
              <h2 id="diff-heading">完整 diff</h2>
              <button
                type="button"
                className="ghost compact"
                onClick={() => void loadDiff()}
                disabled={busy !== null}
              >
                {busy === "diff" ? "读取中…" : "读取 diff"}
              </button>
            </div>
            <p className="hint">
              diff 包含已暂存与未暂存的已跟踪文件，不包含未跟踪文件。
            </p>
            {diff ? (
              <>
                <pre className="code-diff mono">
                  {diff.diff || "没有可显示的 diff。"}
                </pre>
                {diff.truncated ? (
                  <p className="inline-warning">
                    diff 已截断；请在本机终端查看完整内容。
                  </p>
                ) : null}
              </>
            ) : (
              <p className="muted">尚未读取 diff。</p>
            )}
          </section>

          <section className="code-panel" aria-labelledby="write-heading">
            <div className="code-panel-head">
              <h2 id="write-heading">分支、提交与推送</h2>
              <span className="badge">T-015C</span>
            </div>
            <p className="hint">
              分支、提交先在本机完成；推送与 PR 是远程写操作，每次都需要确认并写入
              本机审计。Harness 不会 force push、改写历史、自动合并或删除分支。
            </p>

            <div className="code-write-grid">
              <form className="code-form" onSubmit={createBranch}>
                <h3>创建功能分支</h3>
                <label>
                  新分支名
                  <input
                    value={branchName}
                    onChange={(event) => setBranchName(event.target.value)}
                    placeholder="feature/harness-..."
                    maxLength={200}
                    autoComplete="off"
                  />
                </label>
                <label>
                  基线分支
                  <select
                    value={branchBase}
                    onChange={(event) => setBranchBase(event.target.value)}
                    disabled={!context || context.local_branches.length === 0}
                  >
                    {(context?.local_branches ?? []).map((name) => (
                      <option key={name} value={name}>
                        {name}
                      </option>
                    ))}
                  </select>
                </label>
                <button
                  type="submit"
                  className="ghost compact"
                  disabled={
                    busy !== null ||
                    !context ||
                    workspace.dirty ||
                    !branchName.trim() ||
                    !branchBase
                  }
                >
                  {busy === "branch" ? "创建中…" : "创建并切换分支"}
                </button>
                {workspace.dirty ? (
                  <p className="hint">工作区有变更，先提交或处理后再切换分支。</p>
                ) : null}
              </form>

              <form className="code-form" onSubmit={commitChanges}>
                <h3>提交所选文件</h3>
                <label>
                  提交信息
                  <textarea
                    value={commitMessage}
                    onChange={(event) => setCommitMessage(event.target.value)}
                    rows={3}
                    maxLength={2000}
                    placeholder="说明这次改动的目的"
                  />
                </label>
                <p className="hint">
                  已选 {selectedPaths.length} 个文件。索引中已有暂存内容时后台会拒绝。
                </p>
                <button
                  type="submit"
                  className="ghost compact"
                  disabled={
                    busy !== null ||
                    !context ||
                    protectedBranch ||
                    !identityReady ||
                    selectedPaths.length === 0 ||
                    !commitMessage.trim()
                  }
                >
                  {busy === "commit" ? "提交中…" : "提交所选文件"}
                </button>
                {protectedBranch ? (
                  <p className="inline-warning">
                    当前分支受保护或为默认分支，不能提交；请先创建功能分支。
                  </p>
                ) : null}
                {!identityReady ? (
                  <p className="inline-warning">
                    {context?.identity_detail ||
                      "请先在本机 Git 配置中设置 user.name 与 user.email。"}
                  </p>
                ) : null}
              </form>
            </div>

            <div className="code-write-grid code-write-remote">
              <div className="code-form">
                <h3>推送当前分支</h3>
                <p className="mono">
                  {currentBranch || "（无分支）"} → {workspace.full_name}
                </p>
                <p className="hint">
                  仅推送当前分支；不推送标签、不 force、不改写已推送历史。
                </p>
                <button
                  type="button"
                  className="ghost compact"
                  onClick={() => void pushBranch()}
                  disabled={
                    busy !== null ||
                    !context ||
                    protectedBranch ||
                    !currentBranch
                  }
                >
                  {busy === "push" ? "推送中…" : "确认并推送"}
                </button>
              </div>

              <form className="code-form" onSubmit={createPullRequest}>
                <h3>创建 PR</h3>
                <label>
                  标题
                  <input
                    value={pullTitle}
                    onChange={(event) => setPullTitle(event.target.value)}
                    maxLength={255}
                    placeholder="这次改动做了什么"
                  />
                </label>
                <label>
                  描述
                  <textarea
                    value={pullBody}
                    onChange={(event) => setPullBody(event.target.value)}
                    rows={3}
                    maxLength={10000}
                    placeholder="可选；不会自动合并或批准"
                  />
                </label>
                <label>
                  目标分支
                  <select
                    value={pullBase}
                    onChange={(event) => setPullBase(event.target.value)}
                    disabled={!context || remoteBases.length === 0}
                  >
                    {remoteBases.map((name) => (
                      <option key={name} value={name}>
                        {name}
                      </option>
                    ))}
                  </select>
                </label>
                <button
                  type="submit"
                  className="ghost compact"
                  disabled={
                    busy !== null ||
                    !context ||
                    protectedBranch ||
                    !context.branch_on_remote ||
                    !pullTitle.trim() ||
                    !pullBase
                  }
                >
                  {busy === "pull-request" ? "创建中…" : "确认并创建 PR"}
                </button>
                {!context?.branch_on_remote ? (
                  <p className="hint">当前分支尚未推送，先推送后才能创建 PR。</p>
                ) : null}
                {createdPull ? (
                  <p className="inline-success" role="status">
                    PR #{createdPull.number} 已创建：{" "}
                    <a
                      href={createdPull.html_url}
                      target="_blank"
                      rel="noreferrer"
                    >
                      {createdPull.title}
                    </a>
                  </p>
                ) : null}
              </form>
            </div>
          </section>
        </>
      ) : null}
    </main>
  );
}
