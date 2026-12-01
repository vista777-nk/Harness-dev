import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError, api, streamUrl } from "./api";
import { CreateRunForm } from "./components/CreateRunForm";
import { CredentialPanel } from "./components/CredentialPanel";
import { ModelPanel } from "./components/ModelPanel";
import { PolicyPanel } from "./components/PolicyPanel";
import { ProjectPanel } from "./components/ProjectPanel";
import { RunDetail } from "./components/RunDetail";
import { RunList } from "./components/RunList";
import { TopBar } from "./components/TopBar";
import { mergeEvent } from "./lib/events";
import type {
  ActionCreateInput,
  ActionView,
  AgentLoopCreateInput,
  AgentLoopView,
  CheckpointCreateInput,
  Credential,
  CredentialSaveInput,
  EgressCheckInput,
  EgressDecision,
  Event,
  Health,
  ModelChatInput,
  ModelChatResult,
  ModelProbeInput,
  ModelProbeResult,
  PolicySummary,
  Project,
  ProjectCreateInput,
  ResumeInput,
  Run,
  RunCreateInput,
  RunStatus,
  StreamState,
} from "./types";

const RUN_STATUSES: RunStatus[] = [
  "created",
  "running",
  "interrupted",
  "succeeded",
  "failed",
  "cancelled",
  "unknown",
];

function runIdFromLocation(): string | null {
  if (typeof window === "undefined") return null;
  const value = new URLSearchParams(window.location.search).get("run");
  return value?.trim() || null;
}

function isRunStatus(value: unknown): value is RunStatus {
  return (
    typeof value === "string" && (RUN_STATUSES as string[]).includes(value)
  );
}

function statusFromEvent(event: Event): RunStatus | null {
  if (event.type === "run.status_changed") {
    return isRunStatus(event.payload.to) ? event.payload.to : null;
  }
  if (event.type === "run.interrupted") return "interrupted";
  if (event.type === "run.resumed") return "running";
  return null;
}

export default function App() {
  const [health, setHealth] = useState<Health | null>(null);
  const [unreachable, setUnreachable] = useState(false);
  const [runs, setRuns] = useState<Run[]>([]);
  const [runsLoading, setRunsLoading] = useState(true);
  const [selectedId, setSelectedId] = useState<string | null>(() =>
    runIdFromLocation(),
  );
  const [current, setCurrent] = useState<Run | null>(null);
  const [events, setEvents] = useState<Event[]>([]);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [reloadToken, setReloadToken] = useState(0);
  const [streamState, setStreamState] = useState<StreamState>("idle");
  const [busy, setBusy] = useState(false);
  const [banner, setBanner] = useState<string | null>(null);
  const [shuttingDown, setShuttingDown] = useState(false);
  const [stopped, setStopped] = useState(false);
  const [credentials, setCredentials] = useState<Credential[]>([]);
  const [credentialsLoading, setCredentialsLoading] = useState(true);
  const [credentialBusy, setCredentialBusy] = useState(false);
  const [credentialError, setCredentialError] = useState<string | null>(null);
  const [policies, setPolicies] = useState<PolicySummary | null>(null);
  const [policiesLoading, setPoliciesLoading] = useState(true);
  const [policiesError, setPoliciesError] = useState<string | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectsLoading, setProjectsLoading] = useState(true);
  const [projectsError, setProjectsError] = useState<string | null>(null);
  const [projectBusy, setProjectBusy] = useState(false);
  const [actions, setActions] = useState<ActionView[]>([]);
  const [actionsLoading, setActionsLoading] = useState(false);
  const [actionsError, setActionsError] = useState<string | null>(null);
  const [actionBusy, setActionBusy] = useState(false);
  const [agentLoop, setAgentLoop] = useState<AgentLoopView | null>(null);
  const [agentLoading, setAgentLoading] = useState(false);
  const [agentError, setAgentError] = useState<string | null>(null);
  const [agentBusy, setAgentBusy] = useState(false);
  const sourceRef = useRef<EventSource | null>(null);

  const reportError = useCallback((error: unknown) => {
    if (error instanceof ApiError && error.status === 401) {
      setBanner(
        "当前页面没有会话凭据。请从启动器打开，或访问 /bootstrap?token=<runtime.json 中的 token>。",
      );
      return;
    }
    const detail = error instanceof Error ? error.message : String(error);
    setBanner(`操作失败：${detail}`);
  }, []);

  const loadHealth = useCallback(async () => {
    try {
      const next = await api.health();
      setHealth(next);
      setUnreachable(false);
    } catch {
      setHealth(null);
      setUnreachable(true);
    }
  }, []);

  const loadRuns = useCallback(async () => {
    setRunsLoading(true);
    try {
      setRuns(await api.listRuns());
    } catch (error) {
      reportError(error);
    } finally {
      setRunsLoading(false);
    }
  }, [reportError]);

  const loadCredentials = useCallback(async () => {
    setCredentialsLoading(true);
    try {
      setCredentials(await api.listCredentials());
      setCredentialError(null);
    } catch (error) {
      setCredentialError(error instanceof Error ? error.message : String(error));
      if (error instanceof ApiError && error.status === 401) {
        reportError(error);
      }
    } finally {
      setCredentialsLoading(false);
    }
  }, [reportError]);

  const loadPolicies = useCallback(async () => {
    setPoliciesLoading(true);
    try {
      setPolicies(await api.getPolicies());
      setPoliciesError(null);
    } catch (error) {
      setPoliciesError(error instanceof Error ? error.message : String(error));
      if (error instanceof ApiError && error.status === 401) {
        reportError(error);
      }
    } finally {
      setPoliciesLoading(false);
    }
  }, [reportError]);

  const loadProjects = useCallback(async () => {
    setProjectsLoading(true);
    try {
      setProjects(await api.listProjects());
      setProjectsError(null);
    } catch (error) {
      setProjectsError(error instanceof Error ? error.message : String(error));
      if (error instanceof ApiError && error.status === 401) {
        reportError(error);
      }
    } finally {
      setProjectsLoading(false);
    }
  }, [reportError]);

  const loadActions = useCallback(
    async (runId: string) => {
      setActionsLoading(true);
      try {
        setActions(await api.listActions(runId));
        setActionsError(null);
      } catch (error) {
        setActionsError(error instanceof Error ? error.message : String(error));
        if (error instanceof ApiError && error.status === 401) {
          reportError(error);
        }
      } finally {
        setActionsLoading(false);
      }
    },
    [reportError],
  );

  const loadAgent = useCallback(
    async (runId: string) => {
      setAgentLoading(true);
      try {
        setAgentLoop(await api.getAgent(runId));
        setAgentError(null);
      } catch (error) {
        setAgentError(error instanceof Error ? error.message : String(error));
        if (error instanceof ApiError && error.status === 401) {
          reportError(error);
        }
      } finally {
        setAgentLoading(false);
      }
    },
    [reportError],
  );

  useEffect(() => {
    if (stopped) return;
    void loadHealth();
    void loadRuns();
    void loadCredentials();
    void loadPolicies();
    void loadProjects();
    const timer = window.setInterval(() => void loadHealth(), 15_000);
    return () => window.clearInterval(timer);
  }, [loadHealth, loadRuns, loadCredentials, loadPolicies, loadProjects, stopped]);

  useEffect(() => {
    if (!selectedId) {
      setActions([]);
      setActionsError(null);
      setActionsLoading(false);
      setAgentLoop(null);
      setAgentError(null);
      setAgentLoading(false);
      return;
    }
    void loadActions(selectedId);
    void loadAgent(selectedId);
  }, [selectedId, loadActions, loadAgent, reloadToken]);

  useEffect(() => {
    // Keep the selected run in the URL so a reopened tab can attach by ID.
    const url = new URL(window.location.href);
    if (selectedId) url.searchParams.set("run", selectedId);
    else url.searchParams.delete("run");
    window.history.replaceState(
      null,
      "",
      `${url.pathname}${url.search}${url.hash}`,
    );
  }, [selectedId]);

  useEffect(() => {
    if (!selectedId) {
      sourceRef.current?.close();
      sourceRef.current = null;
      setCurrent(null);
      setEvents([]);
      setDetailError(null);
      setStreamState("idle");
      return;
    }

    let cancelled = false;
    setDetailLoading(true);
    setDetailError(null);
    setCurrent(null);
    setEvents([]);
    setStreamState("connecting");

    async function loadDetail() {
      if (!selectedId) return;
      try {
        const [run, history] = await Promise.all([
          api.getRun(selectedId),
          api.listEvents(selectedId),
        ]);
        if (cancelled) return;

        setCurrent(run);
        setEvents(history);
        setDetailLoading(false);

        const after = history.length ? history[history.length - 1].seq : 0;
        const source = new EventSource(streamUrl(selectedId, after), {
          withCredentials: true,
        });
        sourceRef.current = source;
        source.onopen = () => {
          if (!cancelled) setStreamState("live");
        };
        source.onmessage = (message) => {
          if (cancelled) return;
          try {
            const event = JSON.parse(message.data) as Event;
            setEvents((previous) => mergeEvent(previous, event));
            const nextStatus = statusFromEvent(event);
            if (nextStatus) {
              setCurrent((previous) =>
                previous?.id === event.run_id
                  ? { ...previous, status: nextStatus }
                  : previous,
              );
              setRuns((previous) =>
                previous.map((run) =>
                  run.id === event.run_id
                    ? { ...run, status: nextStatus }
                    : run,
                ),
              );
            }
            if (event.type.startsWith("action.")) {
              void loadActions(event.run_id);
            }
            if (event.type.startsWith("agent.")) {
              void loadAgent(event.run_id);
            }
          } catch (error) {
            console.error("无法解析 SSE 事件", error);
          }
        };
        source.onerror = () => {
          if (cancelled) return;
          setStreamState(
            source.readyState === EventSource.CLOSED ? "closed" : "reconnecting",
          );
        };
      } catch (error) {
        if (cancelled) return;
        setDetailLoading(false);
        setStreamState("closed");
        setDetailError(
          error instanceof Error ? error.message : "任务详情加载失败",
        );
        reportError(error);
      }
    }

    void loadDetail();
    return () => {
      cancelled = true;
      sourceRef.current?.close();
      sourceRef.current = null;
    };
  }, [selectedId, reportError, reloadToken, loadActions, loadAgent]);

  async function createRun(input: RunCreateInput): Promise<boolean> {
    setBusy(true);
    try {
      const run = await api.createRun(input);
      setRuns((previous) => [
        run,
        ...previous.filter((item) => item.id !== run.id),
      ]);
      setSelectedId(run.id);
      setBanner(null);
      return true;
    } catch (error) {
      reportError(error);
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function updateStatus(status: RunStatus): Promise<void> {
    if (!current) return;
    try {
      const updated = await api.updateRunStatus(current.id, status);
      setCurrent(updated);
      setRuns((previous) =>
        previous.map((run) => (run.id === updated.id ? updated : run)),
      );
    } catch (error) {
      reportError(error);
    }
  }

  async function addNote(text: string): Promise<boolean> {
    if (!current) return false;
    try {
      await api.appendEvent(current.id, "note", { text });
      return true;
    } catch (error) {
      reportError(error);
      return false;
    }
  }

  async function createCheckpoint(
    input: CheckpointCreateInput,
  ): Promise<boolean> {
    if (!current) return false;
    try {
      await api.createCheckpoint(current.id, input);
      return true;
    } catch (error) {
      reportError(error);
      return false;
    }
  }

  async function resumeRun(input: ResumeInput): Promise<boolean> {
    if (!current) return false;
    try {
      const updated = await api.resumeRun(current.id, input);
      setCurrent(updated);
      setRuns((previous) =>
        previous.map((run) => (run.id === updated.id ? updated : run)),
      );
      return true;
    } catch (error) {
      reportError(error);
      return false;
    }
  }

  async function createProject(input: ProjectCreateInput): Promise<boolean> {
    setProjectBusy(true);
    try {
      await api.createProject(input);
      await loadProjects();
      return true;
    } catch (error) {
      setProjectsError(error instanceof Error ? error.message : String(error));
      if (error instanceof ApiError && error.status === 401) {
        reportError(error);
      }
      return false;
    } finally {
      setProjectBusy(false);
    }
  }

  async function runActionMutation(
    mutation: () => Promise<ActionView>,
  ): Promise<boolean> {
    if (!current) return false;
    setActionBusy(true);
    try {
      await mutation();
      await loadActions(current.id);
      return true;
    } catch (error) {
      setActionsError(error instanceof Error ? error.message : String(error));
      if (error instanceof ApiError && error.status === 401) {
        reportError(error);
      }
      return false;
    } finally {
      setActionBusy(false);
    }
  }

  async function createAction(input: ActionCreateInput): Promise<boolean> {
    if (!current) return false;
    return runActionMutation(() => api.createAction(current.id, input));
  }

  async function approveAction(
    actionId: string,
    note: string,
  ): Promise<boolean> {
    return runActionMutation(() => api.approveAction(actionId, note));
  }

  async function rejectAction(
    actionId: string,
    note: string,
  ): Promise<boolean> {
    return runActionMutation(() => api.rejectAction(actionId, note));
  }

  async function cancelAction(
    actionId: string,
    note: string,
  ): Promise<boolean> {
    return runActionMutation(() => api.cancelAction(actionId, note));
  }

  async function executeAction(actionId: string): Promise<boolean> {
    return runActionMutation(() => api.executeAction(actionId));
  }

  async function runAgentMutation(
    mutation: () => Promise<AgentLoopView>,
  ): Promise<boolean> {
    if (!current) return false;
    setAgentBusy(true);
    try {
      setAgentLoop(await mutation());
      setAgentError(null);
      await loadActions(current.id);
      return true;
    } catch (error) {
      setAgentError(error instanceof Error ? error.message : String(error));
      if (error instanceof ApiError && error.status === 401) {
        reportError(error);
      }
      return false;
    } finally {
      setAgentBusy(false);
    }
  }

  async function startAgent(input: AgentLoopCreateInput): Promise<boolean> {
    if (!current) return false;
    return runAgentMutation(() => api.startAgent(current.id, input));
  }

  async function continueAgent(): Promise<boolean> {
    if (!current) return false;
    return runAgentMutation(() => api.continueAgent(current.id));
  }

  async function cancelAgent(note: string): Promise<boolean> {
    if (!current) return false;
    return runAgentMutation(() => api.cancelAgent(current.id, note));
  }

  async function saveCredential(input: CredentialSaveInput): Promise<boolean> {
    setCredentialBusy(true);
    try {
      await api.saveCredential(input);
      await loadCredentials();
      return true;
    } catch (error) {
      setCredentialError(error instanceof Error ? error.message : String(error));
      if (error instanceof ApiError && error.status === 401) {
        reportError(error);
      }
      return false;
    } finally {
      setCredentialBusy(false);
    }
  }

  async function checkEgress(input: EgressCheckInput): Promise<EgressDecision> {
    try {
      return await api.checkEgress(input);
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        reportError(error);
      }
      throw error;
    }
  }

  async function probeModels(input: ModelProbeInput): Promise<ModelProbeResult> {
    try {
      return await api.probeModels(input);
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        reportError(error);
      }
      throw error;
    }
  }

  async function sendModelCall(
    runId: string,
    input: ModelChatInput,
  ): Promise<ModelChatResult> {
    try {
      return await api.chatModel(runId, input);
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        reportError(error);
      }
      throw error;
    }
  }

  async function deleteCredential(credential: Credential): Promise<void> {
    setCredentialBusy(true);
    try {
      await api.deleteCredential(credential.provider, credential.profile);
      await loadCredentials();
    } catch (error) {
      setCredentialError(error instanceof Error ? error.message : String(error));
      if (error instanceof ApiError && error.status === 401) {
        reportError(error);
      }
    } finally {
      setCredentialBusy(false);
    }
  }

  async function shutdownHarness(): Promise<void> {
    if (shuttingDown) return;
    const confirmed = window.confirm(
      "停止 Harness 后台？正在运行的动作会被终止并标记为中断，未完成的 Agent 循环会中断。停止后可以关闭此页面，下次双击 Harness.exe 重新启动。",
    );
    if (!confirmed) return;
    setShuttingDown(true);
    try {
      await api.shutdown();
      sourceRef.current?.close();
      sourceRef.current = null;
      setStopped(true);
    } catch (error) {
      setShuttingDown(false);
      reportError(error);
    }
  }

  if (stopped) {
    return (
      <div className="shutdown-screen">
        <div className="shutdown-card" role="status">
          <span className="brand-mark">H</span>
          <h1>Harness 已停止</h1>
          <p>
            本机后台已退出，端口已释放。可以关闭此页面；下次双击
            Harness.exe 会重新启动。
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="app-shell">
      <TopBar
        health={health}
        unreachable={unreachable}
        onShutdown={() => void shutdownHarness()}
        shuttingDown={shuttingDown}
      />

      {banner ? (
        <div className="banner" role="alert">
          <span>{banner}</span>
          <button
            type="button"
            className="banner-close"
            onClick={() => setBanner(null)}
            aria-label="关闭提示"
          >
            ×
          </button>
        </div>
      ) : null}

      <main className="workspace">
        <aside className="panel sidebar">
          <CreateRunForm busy={busy} onCreate={createRun} />
          <ProjectPanel
            projects={projects}
            loading={projectsLoading}
            error={projectsError}
            busy={projectBusy}
            onCreate={createProject}
            onRefresh={() => void loadProjects()}
          />
          <CredentialPanel
            credentials={credentials}
            loading={credentialsLoading}
            busy={credentialBusy}
            error={credentialError}
            onSave={saveCredential}
            onDelete={deleteCredential}
            onRefresh={() => void loadCredentials()}
          />
          <PolicyPanel
            summary={policies}
            loading={policiesLoading}
            error={policiesError}
            onRefresh={() => void loadPolicies()}
            onCheck={checkEgress}
          />
          <ModelPanel
            run={current}
            credentials={credentials}
            onProbe={probeModels}
            onChat={sendModelCall}
          />
          <RunList
            runs={runs}
            selectedId={selectedId}
            loading={runsLoading}
            onSelect={setSelectedId}
            onOpenId={setSelectedId}
            onRefresh={() => void loadRuns()}
          />
        </aside>

        <section className="panel detail" aria-label="任务详情">
          {detailLoading ? (
            <div className="center-state">
              <span className="spinner" aria-hidden="true" />
              <p>正在加载任务…</p>
            </div>
          ) : detailError ? (
            <div className="center-state error-state">
              <h2>任务无法加载</h2>
              <p>{detailError}</p>
              <button
                type="button"
                className="ghost"
                onClick={() => setReloadToken((value) => value + 1)}
              >
                重试
              </button>
            </div>
          ) : current ? (
            <RunDetail
              run={current}
              events={events}
              streamState={streamState}
              onStatus={updateStatus}
              onAddNote={addNote}
              onCreateCheckpoint={createCheckpoint}
              onResume={resumeRun}
              projects={projects}
              actions={actions}
              actionsLoading={actionsLoading}
              actionsError={actionsError}
              actionBusy={actionBusy}
              onCreateAction={createAction}
              onApproveAction={approveAction}
              onRejectAction={rejectAction}
              onCancelAction={cancelAction}
              onExecuteAction={executeAction}
              onRefreshActions={() => void loadActions(current.id)}
              agentLoop={agentLoop}
              agentLoading={agentLoading}
              agentError={agentError}
              agentBusy={agentBusy}
              onStartAgent={startAgent}
              onContinueAgent={continueAgent}
              onCancelAgent={cancelAgent}
              onRefreshAgent={() => void loadAgent(current.id)}
            />
          ) : (
            <div className="center-state">
              <h2>选择一个任务</h2>
              <p>
                左侧任务会显示事件时间线；后台写入的事件会通过 SSE 实时到达。
              </p>
            </div>
          )}
        </section>
      </main>

      <footer className="footer">
        <span>M0.2 · Vite + React + TypeScript · 本机回环工作台</span>
        <span>任务、事件与产物仍以 Python 后台为准。</span>
      </footer>
    </div>
  );
}
