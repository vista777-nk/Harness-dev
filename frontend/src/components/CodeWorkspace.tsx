import { useCallback, useEffect, useState } from "react";

import { api } from "../api";
import type { GitWorkspaceDiff, GitWorkspaceStatus } from "../types";

interface Props {
  projectId: string;
  onBack: () => void;
}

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
  const [diff, setDiff] = useState<GitWorkspaceDiff | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<"fetch" | "pull" | "diff" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [output, setOutput] = useState("");
  const [outputTruncated, setOutputTruncated] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setWorkspace(await api.getGitWorkspace(projectId));
      setDiff(null);
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    void load();
  }, [load]);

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
      setWorkspace(result.workspace);
      setDiff(null);
      setNotice(result.message);
      setOutput(result.output);
      setOutputTruncated(result.output_truncated);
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

  const branch = workspace?.branch || "（无分支）";
  const upstream = workspace?.upstream || "未设置 upstream";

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
                <ul className="code-changes">
                  {workspace.changes.map((change) => (
                    <li key={`${change.code}:${change.path}`}>
                      <span className="code-change-code mono">{change.code}</span>
                      <span className="code-change-path mono">{change.path}</span>
                      <span className="badge">
                        {KIND_LABELS[change.kind] ?? change.kind}
                      </span>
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
        </>
      ) : null}
    </main>
  );
}
