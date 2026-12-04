import { useEffect, useRef, useState, type FormEvent } from "react";

import { parseCheckpoints } from "../lib/checkpoints";
import {
  formatPayload,
  formatTime,
  modelLabel,
  projectLabel,
  streamLabel,
} from "../lib/format";
import type {
  ActionCreateInput,
  ActionView,
  AgentLoopCreateInput,
  AgentLoopView,
  CheckpointCreateInput,
  Event,
  Project,
  ResumeInput,
  Run,
  RunStatus,
  StreamState,
  UsageLedger,
  Workspace,
} from "../types";
import { ActionPanel } from "./ActionPanel";
import { AgentPanel } from "./AgentPanel";
import { CheckpointPanel } from "./CheckpointPanel";
import { Disclosure } from "./Disclosure";
import { StatusBadge } from "./StatusBadge";
import { UsagePanel } from "./UsagePanel";

const STATUS_ACTIONS: Array<{ status: RunStatus; label: string }> = [
  { status: "running", label: "标为运行中" },
  { status: "succeeded", label: "标为成功" },
  { status: "failed", label: "标为失败" },
  { status: "unknown", label: "标为状态不明" },
];

interface Props {
  run: Run;
  events: Event[];
  streamState: StreamState;
  onStatus: (status: RunStatus) => Promise<void>;
  onAddNote: (text: string) => Promise<boolean>;
  onCreateCheckpoint: (input: CheckpointCreateInput) => Promise<boolean>;
  onResume: (input: ResumeInput) => Promise<boolean>;
  projects: Project[];
  workspaces: Workspace[];
  actions: ActionView[];
  actionsLoading: boolean;
  actionsError: string | null;
  actionBusy: boolean;
  onCreateAction: (input: ActionCreateInput) => Promise<boolean>;
  onApproveAction: (actionId: string, note: string) => Promise<boolean>;
  onRejectAction: (actionId: string, note: string) => Promise<boolean>;
  onCancelAction: (actionId: string, note: string) => Promise<boolean>;
  onExecuteAction: (actionId: string) => Promise<boolean>;
  onRefreshActions: () => void;
  agentLoop: AgentLoopView | null;
  agentLoading: boolean;
  agentError: string | null;
  agentBusy: boolean;
  onStartAgent: (input: AgentLoopCreateInput) => Promise<boolean>;
  onContinueAgent: () => Promise<boolean>;
  onCancelAgent: (note: string) => Promise<boolean>;
  onRevokeAgentGrant: (note: string) => Promise<boolean>;
  onRefreshAgent: () => void;
  usage: UsageLedger | null;
  usageLoading: boolean;
  usageError: string | null;
}

export function RunDetail({
  run,
  events,
  streamState,
  onStatus,
  onAddNote,
  onCreateCheckpoint,
  onResume,
  projects,
  workspaces,
  actions,
  actionsLoading,
  actionsError,
  actionBusy,
  onCreateAction,
  onApproveAction,
  onRejectAction,
  onCancelAction,
  onExecuteAction,
  onRefreshActions,
  agentLoop,
  agentLoading,
  agentError,
  agentBusy,
  onStartAgent,
  onContinueAgent,
  onCancelAgent,
  onRevokeAgentGrant,
  onRefreshAgent,
  usage,
  usageLoading,
  usageError,
}: Props) {
  const [note, setNote] = useState("");
  const eventListRef = useRef<HTMLOListElement>(null);
  const { checkpoints, invalidSeqs } = parseCheckpoints(events);
  const executionAttention =
    agentLoop?.status === "requesting" ||
    agentLoop?.status === "waiting_action" ||
    actions.some((action) =>
      ["pending_approval", "approved", "running"].includes(action.status),
    );

  useEffect(() => {
    const list = eventListRef.current;
    if (list) list.scrollTop = list.scrollHeight;
  }, [events.length]);

  async function handleNoteSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = note.trim();
    if (!text) return;
    if (await onAddNote(text)) setNote("");
  }

  return (
    <>
      <div className="run-overview">
        <div className="detail-head">
          <div>
            <p className="eyebrow">RUN {run.id}</p>
            <h2>{run.title}</h2>
            <p className="detail-meta">
              {projectLabel(run.project)} · {modelLabel(run.model)} · 创建{" "}
              {formatTime(run.created_at)}
            </p>
          </div>
          <StatusBadge status={run.status} />
        </div>

        <div className="actions" role="group" aria-label="更新任务状态">
          {STATUS_ACTIONS.map((action) => {
            const requiresResume =
              action.status === "running" &&
              (run.status === "interrupted" || run.status === "unknown");
            return (
              <button
                key={action.status}
                type="button"
                className="ghost compact"
                disabled={run.status === action.status || requiresResume}
                title={
                  requiresResume
                    ? "请先核实外部状态，并通过检查点恢复"
                    : undefined
                }
                onClick={() => void onStatus(action.status)}
              >
                {action.label}
              </button>
            );
          })}
        </div>
      </div>

      <Disclosure
        title="检查点与接回"
        meta={`${checkpoints.length} 个检查点`}
        initialOpen={run.status === "interrupted" || run.status === "unknown"}
      >
        <CheckpointPanel
          run={run}
          checkpoints={checkpoints}
          invalidSeqs={invalidSeqs}
          onCreate={onCreateCheckpoint}
          onResume={onResume}
        />
      </Disclosure>

      <Disclosure
        title="执行与动作"
        meta={agentLoop ? "已有循环" : "尚未启动"}
        initialOpen={executionAttention}
      >
        <div className="execution-panel">
          <AgentPanel
            run={run}
            loop={agentLoop}
            actions={actions}
            loading={agentLoading}
            error={agentError}
            busy={agentBusy}
            onStart={onStartAgent}
            onContinue={onContinueAgent}
            onCancel={onCancelAgent}
            onRevokeGrant={onRevokeAgentGrant}
            onRefresh={onRefreshAgent}
          />

          <ActionPanel
            run={run}
            projects={projects}
            workspaces={workspaces}
            actions={actions}
            loading={actionsLoading}
            error={actionsError}
            busy={actionBusy}
            onCreate={onCreateAction}
            onApprove={onApproveAction}
            onReject={onRejectAction}
            onCancel={onCancelAction}
            onExecute={onExecuteAction}
            onRefresh={onRefreshActions}
          />
        </div>
      </Disclosure>

      <Disclosure
        title="Token 台账"
        meta={
          usage
            ? `${usage.calls} 次模型调用`
            : usageLoading
              ? "读取中"
              : "暂无调用"
        }
      >
        <UsagePanel usage={usage} loading={usageLoading} error={usageError} />
      </Disclosure>

      <section className="events" aria-labelledby="events-heading">
        <div className="section-head">
          <h2 id="events-heading">事件时间线</h2>
          <span className={`stream stream-${streamState}`} aria-live="polite">
            <span className="stream-dot" />
            {streamLabel(streamState)}
          </span>
        </div>

        <form className="note-form" onSubmit={handleNoteSubmit}>
          <input
            value={note}
            onChange={(event) => setNote(event.target.value)}
            required
            maxLength={2000}
            autoComplete="off"
            placeholder="追加一条人工备注，写入同一事件日志"
            aria-label="人工备注"
          />
          <button type="submit" disabled={!note.trim()}>
            追加
          </button>
        </form>

        {events.length === 0 ? (
          <p className="muted events-empty">这条任务还没有事件。</p>
        ) : (
          <ol className="event-list" ref={eventListRef} aria-label="事件列表">
            {events.map((event) => (
              <li className="event" key={event.seq}>
                <div className="event-head">
                  <span className="event-seq">#{event.seq}</span>
                  <time dateTime={event.ts}>{formatTime(event.ts)}</time>
                  <span className="event-type">{event.type}</span>
                </div>
                <pre>{formatPayload(event.payload)}</pre>
              </li>
            ))}
          </ol>
        )}
      </section>
    </>
  );
}
