import { useEffect, useState, type FormEvent } from "react";

import { actionStatusLabel, formatTime } from "../lib/format";
import type {
  ActionStatus,
  ActionView,
  AgentLoopCreateInput,
  AgentLoopView,
  AgentMessage,
  AgentStatus,
  Run,
} from "../types";

const TERMINAL_ACTION_STATUSES = new Set<ActionStatus>([
  "succeeded",
  "failed",
  "timed_out",
  "cancelled",
  "rejected",
  "interrupted",
]);

const AGENT_STATUS_LABELS: Record<AgentStatus, string> = {
  requesting: "请求中",
  waiting_action: "等待动作",
  completed: "已完成",
  failed: "失败",
  limit_reached: "达到上限",
  cancelled: "已取消",
  interrupted: "已中断",
};

const GRANT_STATUS_LABELS: Record<string, string> = {
  active: "只读授权生效中",
  ended: "只读授权已结束",
  revoked: "只读授权已撤销",
  expired: "只读授权已到期",
  interrupted: "只读授权已因重启失效",
};

function useGrantCountdown(initial: number, active: boolean): number {
  const [remaining, setRemaining] = useState(initial);
  useEffect(() => {
    setRemaining(initial);
  }, [initial]);
  useEffect(() => {
    if (!active) return;
    const timer = window.setInterval(
      () => setRemaining((value) => Math.max(0, value - 1)),
      1000,
    );
    return () => window.clearInterval(timer);
  }, [active]);
  return remaining;
}

function formatCountdown(seconds: number): string {
  const minutes = Math.floor(seconds / 60);
  const rest = seconds % 60;
  return `${minutes}:${String(rest).padStart(2, "0")}`;
}

interface ToolResult {
  action_id?: string;
  status?: string;
  exit_code?: number | null;
  stdout_bytes?: number;
  stderr_bytes?: number;
  stdout?: string;
  stderr?: string;
  error_type?: string;
  note?: string;
}

function parseToolResult(content: string): ToolResult | null {
  try {
    const parsed = JSON.parse(content) as unknown;
    if (typeof parsed !== "object" || parsed === null) return null;
    return parsed as ToolResult;
  } catch {
    return null;
  }
}

function isActionStatus(value: string | undefined): value is ActionStatus {
  if (!value) return false;
  return (
    value === "pending_approval" ||
    value === "approved" ||
    value === "running" ||
    value === "succeeded" ||
    value === "failed" ||
    value === "timed_out" ||
    value === "cancelled" ||
    value === "rejected" ||
    value === "interrupted"
  );
}

function ToolMessage({ message }: { message: AgentMessage }) {
  const result = parseToolResult(message.content);
  if (!result) {
    return (
      <li className="agent-message agent-message-tool">
        <span className="agent-role">工具结果</span>
        <pre className="action-output">{message.content}</pre>
      </li>
    );
  }
  const status = isActionStatus(result.status) ? result.status : null;
  return (
    <li className="agent-message agent-message-tool">
      <div className="agent-tool-head">
        <span className="agent-role">工具结果</span>
        {result.action_id ? (
          <span className="mono agent-tool-id">{result.action_id}</span>
        ) : null}
        {status ? (
          <span className={`badge action-${status}`}>
            {actionStatusLabel(status)}
          </span>
        ) : null}
      </div>
      <div className="action-meta">
        退出码 {result.exit_code ?? "—"} · stdout {result.stdout_bytes ?? 0} 字节 ·
        stderr {result.stderr_bytes ?? 0} 字节
      </div>
      {result.note ? <p className="hint">{result.note}</p> : null}
      {result.stdout ? (
        <pre className="action-output">{result.stdout}</pre>
      ) : null}
      {result.stderr ? (
        <pre className="action-output action-output-error">
          {result.stderr}
        </pre>
      ) : null}
    </li>
  );
}

interface Props {
  run: Run;
  loop: AgentLoopView | null;
  actions: ActionView[];
  loading: boolean;
  error: string | null;
  busy: boolean;
  onStart: (input: AgentLoopCreateInput) => Promise<boolean>;
  onContinue: () => Promise<boolean>;
  onCancel: (note: string) => Promise<boolean>;
  onRevokeGrant: (note: string) => Promise<boolean>;
  onRefresh: () => void;
}

const DEFAULT_PROMPT =
  "请先用只读工具（list_files 或 read_file）确认项目根可访问，必要时再提议只读命令；一次只提议一个工具调用。";

export function AgentPanel({
  run,
  loop,
  actions,
  loading,
  error,
  busy,
  onStart,
  onContinue,
  onCancel,
  onRevokeGrant,
  onRefresh,
}: Props) {
  const [provider, setProvider] = useState("deepseek");
  const [profile, setProfile] = useState("default");
  const [model, setModel] = useState("deepseek-chat");
  const [prompt, setPrompt] = useState(DEFAULT_PROMPT);
  const [maxSteps, setMaxSteps] = useState("4");
  const [maxTotalTokens, setMaxTotalTokens] = useState("10000");
  const [maxTokens, setMaxTokens] = useState("1024");
  const [grantEnabled, setGrantEnabled] = useState(false);
  const [wallSeconds, setWallSeconds] = useState("900");
  const [cancelNote, setCancelNote] = useState("");
  const [revokeNote, setRevokeNote] = useState("");

  const active =
    loop?.status === "requesting" || loop?.status === "waiting_action";
  const lastAction =
    (loop?.last_action_id
      ? actions.find((item) => item.id === loop.last_action_id)
      : null) ??
    loop?.last_action ??
    null;
  const actionTerminal = lastAction
    ? TERMINAL_ACTION_STATUSES.has(lastAction.status)
    : false;

  const steps = Number.parseInt(maxSteps, 10);
  const tokens = Number.parseInt(maxTotalTokens, 10);
  const callTokens = Number.parseInt(maxTokens, 10);
  const wall = Number.parseInt(wallSeconds, 10);
  const grantActive = loop?.grant?.status === "active";
  const remaining = useGrantCountdown(
    loop?.wall_clock_remaining_seconds ?? 0,
    grantActive && active,
  );
  const numbersValid =
    Number.isFinite(steps) &&
    steps >= 1 &&
    steps <= 12 &&
    Number.isFinite(tokens) &&
    tokens >= 1 &&
    tokens <= 200_000 &&
    Number.isFinite(callTokens) &&
    callTokens >= 1 &&
    callTokens <= 8192 &&
    (!grantEnabled ||
      (Number.isFinite(wall) && wall >= 1 && wall <= 900));
  const canStart =
    run.status === "running" &&
    Boolean(run.project?.trim()) &&
    Boolean(prompt.trim()) &&
    Boolean(provider.trim()) &&
    Boolean(profile.trim()) &&
    Boolean(model.trim()) &&
    numbersValid;

  async function handleStart(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canStart) return;
    const input: AgentLoopCreateInput = {
      provider: provider.trim().toLowerCase(),
      profile: profile.trim().toLowerCase(),
      model: model.trim(),
      prompt,
      data_classes: ["prompt"],
      temperature: null,
      max_tokens: callTokens,
      max_steps: steps,
      max_total_tokens: tokens,
    };
    if (grantEnabled) {
      input.grant = {
        tools: ["list_files", "read_file"],
        max_wall_clock_seconds: wall,
      };
    }
    await onStart(input);
  }

  async function handleCancel() {
    const note = cancelNote.trim();
    if (!note) return;
    if (await onCancel(note)) setCancelNote("");
  }

  async function handleRevoke() {
    if (await onRevokeGrant(revokeNote.trim())) setRevokeNote("");
  }

  function actionHint(): string {
    if (!lastAction) {
      return "模型已提议动作，但动作记录还没有返回；请刷新。";
    }
    if (lastAction.status === "pending_approval") {
      return "下一步：在下方「本机动作」面板批准或拒绝该动作；批准后再单独执行。";
    }
    if (lastAction.status === "approved") {
      return "下一步：在下方「本机动作」面板执行该动作。";
    }
    if (lastAction.status === "running") {
      return "下一步：等待动作结束；Harness 不会自动继续。";
    }
    return "动作已结束。点「继续循环」把有界结果回填给模型；这会再次经过数据出机策略。";
  }

  return (
    <section className="agent-panel" aria-labelledby="agent-heading">
      <div className="section-head">
        <h2 id="agent-heading">Agent 循环</h2>
        <button
          type="button"
          className="ghost compact"
          onClick={onRefresh}
          disabled={loading || busy}
        >
          刷新
        </button>
      </div>

      <p className="hint">
        模型只能提议项目已启用的工具（<span className="mono">run_command</span>、
        <span className="mono">list_files</span>、
        <span className="mono">read_file</span>）；Harness
        校验后创建动作。默认不执行，批准、执行与「继续循环」是三个独立动作。
        若本轮启用只读授权，<span className="mono">list_files</span>/
        <span className="mono">read_file</span> 会自动批准并执行，仍写入可见事件；
        <span className="mono">run_command</span> 仍需逐次批准与执行。工具结果只回填
        有界输出与元数据（命令 stdout/stderr 前 2 KiB、文件正文前 16 KiB），并再次
        经过项目数据出机策略。
      </p>

      {error ? (
        <p className="inline-error" role="alert">
          {error}
        </p>
      ) : null}

      {loading && !loop ? <p className="muted">正在读取循环…</p> : null}

      {loop ? (
        <div className="agent-state">
          <div className="agent-state-head">
            <span className={`badge agent-${loop.status}`}>
              {AGENT_STATUS_LABELS[loop.status]}
            </span>
            <span className="action-meta">
              步 {loop.steps}/{loop.max_steps} ·{" "}
              {loop.usage_unknown
                ? `token 用量未知（已记录 ${loop.tokens_used}）`
                : `${loop.tokens_used}/${loop.max_total_tokens} tokens`}{" "}
              · {loop.provider}/{loop.profile} · {loop.model}
            </span>
          </div>
          <p className="action-meta">
            项目 {loop.project_name} · 启动 {formatTime(loop.created_at)}
          </p>
          {loop.grant ? (
            <div className="grant-state">
              <div className="grant-head">
                <span className={`badge grant-${loop.grant.status}`}>
                  {GRANT_STATUS_LABELS[loop.grant.status] ??
                    loop.grant.status}
                </span>
                <span className="action-meta">
                  工具 {loop.grant.tools.join("、")} · 墙钟剩余{" "}
                  {loop.grant.status === "active"
                    ? formatCountdown(remaining)
                    : "—"}{" "}
                  · 到期 {formatTime(loop.grant.expires_at)}
                </span>
              </div>
              {loop.grant.status === "active" ? (
                <div className="grant-revoke">
                  <input
                    value={revokeNote}
                    onChange={(event) => setRevokeNote(event.target.value)}
                    maxLength={2000}
                    disabled={busy}
                    placeholder="撤销说明（可选）"
                    aria-label="撤销授权说明"
                  />
                  <button
                    type="button"
                    className="danger compact"
                    disabled={busy}
                    onClick={() => void handleRevoke()}
                  >
                    撤销只读授权
                  </button>
                </div>
              ) : loop.grant.end_reason ? (
                <p className="hint">结束原因：{loop.grant.end_reason}</p>
              ) : null}
            </div>
          ) : null}
          {loop.error_detail ? (
            <p className="inline-error" role="alert">
              {loop.error_detail}
            </p>
          ) : null}

          <ol className="agent-transcript" aria-label="Agent 对话记录">
            {loop.messages.map((message, index) => {
              if (message.role === "system") return null;
              if (message.role === "tool") {
                return <ToolMessage key={`${index}-tool`} message={message} />;
              }
              if (message.role === "assistant") {
                return (
                  <li
                    className="agent-message agent-message-assistant"
                    key={`${index}-assistant`}
                  >
                    <span className="agent-role">助手</span>
                    {message.content ? <p>{message.content}</p> : null}
                    {message.tool_calls.length > 0 ? (
                      <p className="agent-tool-proposal">
                        提议工具：
                        {message.tool_calls
                          .map((call) => call.name)
                          .join("、")}
                      </p>
                    ) : null}
                  </li>
                );
              }
              return (
                <li
                  className="agent-message agent-message-user"
                  key={`${index}-user`}
                >
                  <span className="agent-role">用户</span>
                  <p>{message.content}</p>
                </li>
              );
            })}
          </ol>

          {loop.status === "waiting_action" ? (
            <div className="agent-next">
              <p className="hint">{actionHint()}</p>
              <div className="agent-actions">
                <button
                  type="button"
                  className="primary compact"
                  disabled={busy || !actionTerminal || run.status !== "running"}
                  title={
                    run.status !== "running"
                      ? "任务必须处于运行中"
                      : !actionTerminal
                        ? "先完成下方动作"
                        : undefined
                  }
                  onClick={() => void onContinue()}
                >
                  {busy ? "请求中…" : "继续循环"}
                </button>
              </div>
              <label className="stack agent-cancel">
                取消循环说明（不改动已提议动作）
                <input
                  value={cancelNote}
                  onChange={(event) => setCancelNote(event.target.value)}
                  maxLength={2000}
                  placeholder="例如：本轮先停，动作稍后人工处理"
                />
              </label>
              <button
                type="button"
                className="danger compact"
                disabled={busy || !cancelNote.trim()}
                onClick={() => void handleCancel()}
              >
                取消循环
              </button>
            </div>
          ) : null}
        </div>
      ) : (
        <p className="muted">
          还没有 Agent 循环。启动后模型每步最多提议一个命令；动作必须由你批准并执行。
        </p>
      )}

      {!active ? (
        <>
          <h3 className="agent-subhead">
            {loop ? "开始新循环" : "启动循环"}
          </h3>
          {run.status !== "running" ? (
            <p className="policy-empty">
              任务当前不是运行中；请先在上方把任务标为运行中。
            </p>
          ) : !run.project?.trim() ? (
            <p className="policy-empty">
              任务未设置项目，无法绑定工具白名单。
            </p>
          ) : null}
          <form className="stack agent-form" onSubmit={handleStart}>
            <div className="field-row">
              <label>
                Provider
                <select
                  value={provider}
                  onChange={(event) => {
                    setProvider(event.target.value);
                    setModel(
                      event.target.value === "openai"
                        ? "gpt-4o-mini"
                        : "deepseek-chat",
                    );
                  }}
                  disabled={busy}
                >
                  <option value="deepseek">deepseek</option>
                  <option value="openai">openai</option>
                </select>
              </label>
              <label>
                Profile
                <input
                  value={profile}
                  onChange={(event) => setProfile(event.target.value)}
                  maxLength={64}
                  disabled={busy}
                  autoComplete="off"
                  spellCheck={false}
                />
              </label>
            </div>
            <label>
              模型
              <input
                value={model}
                onChange={(event) => setModel(event.target.value)}
                maxLength={200}
                disabled={busy}
                autoComplete="off"
                spellCheck={false}
              />
            </label>
            <label>
              任务提示
              <textarea
                value={prompt}
                onChange={(event) => setPrompt(event.target.value)}
                rows={3}
                maxLength={20_000}
                disabled={busy}
                spellCheck={false}
              />
            </label>
            <div className="field-row">
              <label>
                最大步数
                <input
                  type="number"
                  min={1}
                  max={12}
                  value={maxSteps}
                  onChange={(event) => setMaxSteps(event.target.value)}
                  disabled={busy}
                />
              </label>
              <label>
                总 token 上限
                <input
                  type="number"
                  min={1}
                  max={200_000}
                  value={maxTotalTokens}
                  onChange={(event) => setMaxTotalTokens(event.target.value)}
                  disabled={busy}
                />
              </label>
              <label>
                单次 max_tokens
                <input
                  type="number"
                  min={1}
                  max={8192}
                  value={maxTokens}
                  onChange={(event) => setMaxTokens(event.target.value)}
                  disabled={busy}
                />
              </label>
            </div>
            <label className="checkbox-row">
              <input
                type="checkbox"
                checked={grantEnabled}
                onChange={(event) => setGrantEnabled(event.target.checked)}
                disabled={busy}
              />
              本轮只读授权（list_files/read_file 自动批准并执行；命令仍需逐次批准）
            </label>
            {grantEnabled ? (
              <label>
                授权墙钟（秒，含审批等待，最长 900）
                <input
                  type="number"
                  min={1}
                  max={900}
                  value={wallSeconds}
                  onChange={(event) => setWallSeconds(event.target.value)}
                  disabled={busy}
                />
              </label>
            ) : null}
            <button
              type="submit"
              className="primary"
              disabled={busy || !canStart}
            >
              {busy ? "请求中…" : loop ? "开始新循环" : "启动循环"}
            </button>
          </form>
        </>
      ) : null}
    </section>
  );
}
