import { useEffect, useState, type FormEvent } from "react";

import { actionStatusLabel, formatTime } from "../lib/format";
import type {
  ActionCreateInput,
  ActionView,
  Project,
  Run,
  Workspace,
} from "../types";

interface Props {
  run: Run;
  projects: Project[];
  workspaces: Workspace[];
  actions: ActionView[];
  loading: boolean;
  error: string | null;
  busy: boolean;
  onCreate: (input: ActionCreateInput) => Promise<boolean>;
  onApprove: (actionId: string, note: string) => Promise<boolean>;
  onReject: (actionId: string, note: string) => Promise<boolean>;
  onCancel: (actionId: string, note: string) => Promise<boolean>;
  onExecute: (actionId: string) => Promise<boolean>;
  onRefresh: () => void;
}

function ArtifactLink({
  label,
  artifact,
}: {
  label: string;
  artifact: ActionView["stdout_artifact"];
}) {
  if (!artifact) return null;
  return (
    <a
      className="artifact-link"
      href={`/api/artifacts/${artifact.sha256}`}
      download={artifact.name}
    >
      {label}（{artifact.size} 字节）
    </a>
  );
}

const KIND_LABELS: Record<string, string> = {
  windows_local: "Windows 本机",
  wsl2: "WSL2",
  ssh_remote: "SSH 远端",
};

const TOOL_LABELS: Record<string, string> = {
  run_command: "命令",
  list_files: "列目录",
  read_file: "读文件",
};

function durationLabel(durationMs: number | null): string {
  if (durationMs === null) return "—";
  return durationMs >= 1000
    ? `${(durationMs / 1000).toFixed(1)} 秒`
    : `${durationMs} 毫秒`;
}

export function ActionPanel({
  run,
  projects,
  workspaces,
  actions,
  loading,
  error,
  busy,
  onCreate,
  onApprove,
  onReject,
  onCancel,
  onExecute,
  onRefresh,
}: Props) {
  const [projectId, setProjectId] = useState("");
  const [executable, setExecutable] = useState("");
  const [argsText, setArgsText] = useState("");
  const [cwd, setCwd] = useState(".");
  const [timeoutSeconds, setTimeoutSeconds] = useState("300");
  const [expectedExitCode, setExpectedExitCode] = useState("0");
  const [purpose, setPurpose] = useState("");
  const [decisionNote, setDecisionNote] = useState("");

  const runWorkspace = workspaces.find(
    (workspace) => workspace.id === run.workspace_id,
  );
  const workspaceUnavailable = Boolean(run.workspace_id) && !runWorkspace;
  const scopedProjects = runWorkspace
    ? projects.filter((project) => project.id === runWorkspace.project_id)
    : projects;
  const commandProjects = scopedProjects.filter((project) =>
    project.allowed_tools.includes("run_command"),
  );

  useEffect(() => {
    if (runWorkspace) {
      setProjectId(runWorkspace.project_id);
      return;
    }
    const selected = projects.find((project) => project.id === projectId);
    if (selected && selected.allowed_tools.includes("run_command")) return;
    const preferred = commandProjects.find(
      (project) => project.name === run.project,
    );
    setProjectId((preferred ?? commandProjects[0])?.id ?? "");
    // commandProjects is derived from projects; depend on the stable inputs.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projects, workspaces, run.project, run.workspace_id, projectId]);

  async function handleCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const command = executable.trim();
    if (!projectId || !command || !purpose.trim()) return;
    const args = argsText
      .split("\n")
      .map((line) => line.trim())
      .filter(Boolean);
    const timeout = Number.parseInt(timeoutSeconds, 10);
    const expected = Number.parseInt(expectedExitCode, 10);
    if (!Number.isFinite(timeout) || !Number.isFinite(expected)) return;
    const ok = await onCreate({
      project_id: projectId,
      tool: "run_command",
      argv: [command, ...args],
      cwd: cwd.trim() || ".",
      timeout_seconds: timeout,
      expected_exit_code: expected,
      purpose: purpose.trim(),
    });
    if (ok) {
      setExecutable("");
      setArgsText("");
      setPurpose("");
    }
  }

  async function decide(
    actionId: string,
    mode: "approve" | "reject" | "cancel",
  ): Promise<void> {
    const note = decisionNote.trim();
    if (!note) return;
    const ok =
      mode === "approve"
        ? await onApprove(actionId, note)
        : mode === "reject"
          ? await onReject(actionId, note)
          : await onCancel(actionId, note);
    if (ok) setDecisionNote("");
  }

  return (
    <section className="action-panel" aria-labelledby="actions-heading">
      <div className="section-head">
        <h2 id="actions-heading">本机动作</h2>
        <button
          type="button"
          className="ghost compact"
          onClick={onRefresh}
          disabled={loading}
        >
          刷新
        </button>
      </div>

      {runWorkspace ? (
        runWorkspace.kind === "wsl2" ? (
          <p className="hint">
            命令将通过 <span className="mono">wsl.exe</span> 在 WSL2 工作区
            “{runWorkspace.name}”（发行版 {runWorkspace.distro}）内运行，目标根{" "}
            <span className="mono">{runWorkspace.root}</span>；cwd 使用发行版
            POSIX 相对路径。<strong>没有沙箱或网络隔离</strong>。超时或取消
            会终止该动作的 WSL 进程组；确认失败时界面标记“停止结果未知”，
            WSL 内进程可能残留。
          </p>
        ) : runWorkspace.kind === "ssh_remote" ? (
          <p className="hint">
            命令将通过系统 OpenSSH 以显式 argv 在工作区“{runWorkspace.name}”的
            目标根 <span className="mono">{runWorkspace.root}</span> 内运行；
            不提供 TTY、交互式 Shell 或自动重连，<strong>远端没有沙箱</strong>。
            批准并执行会把该次命令行与输出带出本机；超时或取消只终止本机 ssh
            客户端，远端进程可能残留，界面会标记“停止结果未知”。
          </p>
        ) : (
          <p className="hint">
            命令以当前 Windows 用户权限在工作区“{runWorkspace.name}”的目标根{" "}
            <span className="mono">{runWorkspace.root}</span> 内运行，
            <strong>没有沙箱或网络隔离</strong>；超时或取消会终止整棵进程树，
            Job 绑定失败时只终止直接子进程并在结果中标注。argv 会写入事件日志，
            请勿在参数中放密钥。
          </p>
        )
      ) : (
        <p className="hint">
          命令以当前 Windows 用户权限运行，<strong>没有沙箱或网络隔离</strong>；
          argv 会写入事件日志，请勿在参数中放密钥。创建只登记提议，必须逐次批准，
          再单独执行。未绑定工作区时，超时或取消只终止直接子进程。
        </p>
      )}

      {workspaceUnavailable ? (
        <p className="inline-error" role="alert">
          任务绑定的工作区已不存在；新动作会被拒绝，请重新登记工作区或新建未绑定
          工作区的任务。
        </p>
      ) : null}

      {error ? (
        <p className="inline-error" role="alert">
          {error}
        </p>
      ) : null}

      {workspaceUnavailable ? null : commandProjects.length === 0 ? (
        <p className="muted">
          没有启用 <span className="mono">run_command</span> 的项目；请先在右侧
          「项目」标签登记项目根并启用工具。
        </p>
      ) : (
        <form className="stack action-form" onSubmit={handleCreate}>
          <div className="field-row">
            <label>
              项目
              <select
                value={projectId}
                onChange={(event) => setProjectId(event.target.value)}
              >
                {commandProjects.map((project) => (
                  <option key={project.id} value={project.id}>
                    {project.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              工作目录（相对目标根）
              <input
                value={cwd}
                onChange={(event) => setCwd(event.target.value)}
                maxLength={1000}
                placeholder="."
              />
            </label>
          </div>
          <label>
            可执行文件
            <input
              value={executable}
              onChange={(event) => setExecutable(event.target.value)}
              required
              maxLength={1000}
              placeholder={
                runWorkspace?.kind === "wsl2"
                  ? "例如：python3 或 /usr/bin/python3"
                  : "例如：E:\\anaconda3\\python.exe 或 python"
              }
              autoComplete="off"
            />
          </label>
          <label>
            参数（每行一个，不经 shell）
            <textarea
              value={argsText}
              onChange={(event) => setArgsText(event.target.value)}
              rows={3}
              maxLength={8000}
              placeholder={"-m\nexp.verify_numbers"}
            />
          </label>
          <div className="field-row">
            <label>
              超时（秒）
              <input
                type="number"
                min={1}
                max={3600}
                value={timeoutSeconds}
                onChange={(event) => setTimeoutSeconds(event.target.value)}
                required
              />
            </label>
            <label>
              期望退出码
              <input
                type="number"
                min={-255}
                max={255}
                value={expectedExitCode}
                onChange={(event) => setExpectedExitCode(event.target.value)}
                required
              />
            </label>
          </div>
          <label>
            目的（写入事件日志）
            <input
              value={purpose}
              onChange={(event) => setPurpose(event.target.value)}
              required
              maxLength={1000}
              placeholder="例如：复跑只读数值一致性检查"
            />
          </label>
          <button
            type="submit"
            className="ghost"
            disabled={
              busy ||
              workspaceUnavailable ||
              !projectId ||
              !executable.trim() ||
              !purpose.trim() ||
              !Number.isFinite(Number.parseInt(timeoutSeconds, 10)) ||
              !Number.isFinite(Number.parseInt(expectedExitCode, 10))
            }
          >
            {busy ? "提交中…" : "提议动作（不执行）"}
          </button>
        </form>
      )}

      <label className="stack action-decision">
        审批/取消说明（批准、拒绝或取消时必填）
        <input
          value={decisionNote}
          onChange={(event) => setDecisionNote(event.target.value)}
          maxLength={2000}
          placeholder="例如：已核对路径与参数，允许执行"
        />
      </label>

      {loading ? (
        <p className="muted">正在读取动作…</p>
      ) : actions.length === 0 ? (
        <p className="muted">这条任务还没有本机动作。</p>
      ) : (
        <ol className="action-list" aria-label="本机动作列表">
          {actions.map((action) => {
            const terminal = [
              "succeeded",
              "failed",
              "timed_out",
              "cancelled",
              "rejected",
              "interrupted",
            ].includes(action.status);
            return (
              <li className="action-item" key={action.id}>
                <div className="action-head">
                  <span className="mono action-id">{action.id}</span>
                  <span className="badge">{TOOL_LABELS[action.tool] ?? action.tool}</span>
                  <span className={`badge action-${action.status}`}>
                    {actionStatusLabel(action.status)}
                  </span>
                  {action.approval_source === "grant" ? (
                    <span className="badge grant-active">授权自动</span>
                  ) : null}
                </div>
                {action.tool === "run_command" ? (
                  <code className="action-command">{action.argv.join(" ")}</code>
                ) : (
                  <code className="action-command">
                    {TOOL_LABELS[action.tool] ?? action.tool}：{action.path}
                  </code>
                )}
                <div className="action-meta">
                  {action.project_name} ·{" "}
                  {action.workspace_id
                    ? `工作区 ${action.workspace_name}（${KIND_LABELS[action.target_kind] ?? action.target_kind}）`
                    : "项目根"}{" "}
                  {action.tool === "run_command" ? (
                    <>
                      · cwd {action.cwd} · {action.timeout_seconds} 秒 · 期望退出码{" "}
                      {action.expected_exit_code}
                    </>
                  ) : null}
                </div>
                {action.target_root ? (
                  <div className="action-meta">
                    目标根 {action.target_root}
                    {action.target_distro
                      ? ` · 发行版 ${action.target_distro}`
                      : ""}
                  </div>
                ) : null}
                <p className="action-purpose">{action.purpose}</p>

                {action.status === "pending_approval" ? (
                  <div className="action-buttons">
                    <button
                      type="button"
                      className="primary compact"
                      disabled={busy || !decisionNote.trim()}
                      onClick={() => void decide(action.id, "approve")}
                    >
                      批准
                    </button>
                    <button
                      type="button"
                      className="danger"
                      disabled={busy || !decisionNote.trim()}
                      onClick={() => void decide(action.id, "reject")}
                    >
                      拒绝
                    </button>
                  </div>
                ) : null}

                {action.status === "approved" ? (
                  <div className="action-buttons">
                    <button
                      type="button"
                      className="primary compact"
                      disabled={busy || run.status !== "running"}
                      title={
                        run.status !== "running"
                          ? "任务必须处于运行中"
                          : undefined
                      }
                      onClick={() => void onExecute(action.id)}
                    >
                      执行
                    </button>
                    <button
                      type="button"
                      className="danger"
                      disabled={busy || !decisionNote.trim()}
                      onClick={() => void decide(action.id, "cancel")}
                    >
                      取消
                    </button>
                  </div>
                ) : null}

                {action.status === "running" ? (
                  <div className="action-buttons">
                    <span className="muted">
                      {action.pid_scope === "wsl_bridge"
                        ? "wsl.exe pid"
                        : action.pid_scope === "ssh_client"
                          ? "本机 ssh 客户端 pid"
                          : "pid"}{" "}
                      {action.pid ?? "—"} · 已运行{" "}
                      {formatTime(action.started_at ?? action.updated_at)}
                    </span>
                    <button
                      type="button"
                      className="danger"
                      disabled={busy || !decisionNote.trim()}
                      onClick={() => void decide(action.id, "cancel")}
                    >
                      取消
                    </button>
                  </div>
                ) : null}

                {terminal ? (
                  <div className="action-result">
                    {action.tool === "run_command" ? (
                      <>
                        <div className="action-meta">
                          退出码 {action.exit_code ?? "—"} · 耗时{" "}
                          {durationLabel(action.duration_ms)} · stdout{" "}
                          {action.stdout_bytes} 字节
                          {action.stdout_truncated ? "（已截断）" : ""} · stderr{" "}
                          {action.stderr_bytes} 字节
                          {action.stderr_truncated ? "（已截断）" : ""}
                        </div>
                        {action.error_detail ? (
                          <p className="inline-error">{action.error_detail}</p>
                        ) : null}
                        {action.stop_result === "unknown" ? (
                          <p className="inline-error">
                            停止结果未知：
                            {action.target_kind === "ssh_remote"
                              ? "远端进程可能仍在运行，请自行核实。"
                              : "WSL 内进程可能仍在运行，请自行核实。"}
                          </p>
                        ) : action.stop_result ===
                          "process_tree_terminated" ? (
                          <p className="muted">
                            已确认终止该动作的进程树；这不是沙箱边界。
                          </p>
                        ) : null}
                        <div className="action-artifacts">
                          <ArtifactLink
                            label="stdout"
                            artifact={action.stdout_artifact}
                          />
                          <ArtifactLink
                            label="stderr"
                            artifact={action.stderr_artifact}
                          />
                        </div>
                        {action.stdout_preview ? (
                          <pre className="action-output">
                            {action.stdout_preview}
                          </pre>
                        ) : null}
                        {action.stderr_preview ? (
                          <pre className="action-output action-output-error">
                            {action.stderr_preview}
                          </pre>
                        ) : null}
                      </>
                    ) : (
                      <>
                        <div className="action-meta">
                          {action.tool === "list_files"
                            ? `条目 ${action.file_entries.length} 个`
                            : `文件 ${action.file_size} 字节 · sha256 ${action.file_sha256.slice(0, 12)}…`}
                          {action.file_truncated ? " · 结果已截断" : ""} · 耗时{" "}
                          {durationLabel(action.duration_ms)}
                        </div>
                        {action.resolved_path ? (
                          <div className="action-meta">
                            实际路径 {action.resolved_path}
                          </div>
                        ) : null}
                        {action.error_detail ? (
                          <p className="inline-error">{action.error_detail}</p>
                        ) : null}
                        <div className="action-artifacts">
                          <ArtifactLink
                            label={
                              action.tool === "list_files"
                                ? "目录清单"
                                : "文件内容"
                            }
                            artifact={action.file_artifact}
                          />
                        </div>
                        {action.tool === "list_files" &&
                        action.file_entries.length ? (
                          <pre className="action-output">
                            {action.file_entries
                              .map(
                                (entry) =>
                                  `${entry.kind}\t${entry.size ?? ""}\t${entry.path}`,
                              )
                              .join("\n")}
                          </pre>
                        ) : null}
                        {action.tool === "read_file" &&
                        action.file_preview ? (
                          <pre className="action-output">
                            {action.file_preview}
                          </pre>
                        ) : null}
                      </>
                    )}
                  </div>
                ) : null}
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}
