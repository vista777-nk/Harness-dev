import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError, api, streamUrl } from "./api";
import { CreateRunForm } from "./components/CreateRunForm";
import { CodeWorkspace } from "./components/CodeWorkspace";
import { CredentialPanel } from "./components/CredentialPanel";
import { GiteaPanel } from "./components/GiteaPanel";
import { MemoryPanel } from "./components/MemoryPanel";
import { ModelPanel } from "./components/ModelPanel";
import { PolicyPanel } from "./components/PolicyPanel";
import { ProjectPanel } from "./components/ProjectPanel";
import { RunDetail } from "./components/RunDetail";
import { RunList } from "./components/RunList";
import { TopBar } from "./components/TopBar";
import { WorkspacePanel } from "./components/WorkspacePanel";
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
  GiteaRepo,
  GiteaRepoDetail,
  GiteaStatus,
  GitWorkspaceCloneInput,
  GitWorkspaceSummary,
  Health,
  ModelChatInput,
  ModelChatResult,
  ModelProbeInput,
  ModelProbeResult,
  PolicyDraft,
  PolicyPreviewResult,
  PolicySaveResult,
  PolicySummary,
  PolicyUpdateInput,
  Project,
  ProjectCreateInput,
  ResumeInput,
  Run,
  RunCreateInput,
  RunStatus,
  StreamState,
  UsageLedger,
  Workspace,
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

const CONTROL_TABS = [
  { id: "task", label: "新建" },
  { id: "project", label: "项目" },
  { id: "workspace", label: "工作区" },
  { id: "credentials", label: "凭证" },
  { id: "policy", label: "策略" },
  { id: "model", label: "模型" },
  { id: "gitea", label: "Gitea" },
  { id: "memory", label: "检索" },
] as const;

type ControlTab = (typeof CONTROL_TABS)[number]["id"];
type Theme = "light" | "dark";

function initialTheme(): Theme {
  if (typeof window === "undefined") return "light";
  try {
    const stored = window.localStorage.getItem("harness-theme");
    if (stored === "light" || stored === "dark") return stored;
  } catch {
    // 本地存储不可用时按系统偏好，不阻塞工作台。
  }
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches
    ? "dark"
    : "light";
}

function initialInspectorOpen(): boolean {
  if (typeof window === "undefined") return true;
  // 窄屏上右侧控制面板是抽屉；默认收起，避免首屏遮住任务详情。
  return !window.matchMedia?.("(max-width: 1120px)").matches;
}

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
  const [bannerKind, setBannerKind] = useState<"error" | "success">("error");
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
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [actions, setActions] = useState<ActionView[]>([]);
  const [actionsLoading, setActionsLoading] = useState(false);
  const [actionsError, setActionsError] = useState<string | null>(null);
  const [actionBusy, setActionBusy] = useState(false);
  const [agentLoop, setAgentLoop] = useState<AgentLoopView | null>(null);
  const [agentLoading, setAgentLoading] = useState(false);
  const [agentError, setAgentError] = useState<string | null>(null);
  const [agentBusy, setAgentBusy] = useState(false);
  const [usage, setUsage] = useState<UsageLedger | null>(null);
  const [usageLoading, setUsageLoading] = useState(false);
  const [usageError, setUsageError] = useState<string | null>(null);
  const [giteaStatus, setGiteaStatus] = useState<GiteaStatus | null>(null);
  const [giteaRepos, setGiteaRepos] = useState<GiteaRepo[]>([]);
  const [giteaSelected, setGiteaSelected] = useState<GiteaRepoDetail | null>(
    null,
  );
  const [giteaLoading, setGiteaLoading] = useState(false);
  const [giteaDetailLoading, setGiteaDetailLoading] = useState(false);
  const [giteaError, setGiteaError] = useState<string | null>(null);
  const [giteaWorkspaces, setGiteaWorkspaces] = useState<
    GitWorkspaceSummary[]
  >([]);
  const [giteaWorkspaceWarnings, setGiteaWorkspaceWarnings] = useState<
    string[]
  >([]);
  const [giteaCloneBusy, setGiteaCloneBusy] = useState(false);
  const [codeWorkspaceId, setCodeWorkspaceId] = useState<string | null>(null);
  const [theme, setTheme] = useState<Theme>(initialTheme);
  const [inspectorOpen, setInspectorOpen] = useState(initialInspectorOpen);
  const [controlTab, setControlTab] = useState<ControlTab>("task");
  const sourceRef = useRef<EventSource | null>(null);

  const reportError = useCallback((error: unknown) => {
    setBannerKind("error");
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

  const loadWorkspaces = useCallback(async () => {
    try {
      setWorkspaces(await api.listWorkspaces());
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        reportError(error);
      }
    }
  }, [reportError]);

  const loadGitea = useCallback(async () => {
    setGiteaLoading(true);
    setGiteaError(null);
    try {
      const next = await api.giteaStatus();
      setGiteaStatus(next);
      try {
        const local = await api.listGitWorkspaces();
        setGiteaWorkspaces(local.workspaces);
        setGiteaWorkspaceWarnings(local.warnings);
      } catch (localError) {
        setGiteaWorkspaces([]);
        setGiteaWorkspaceWarnings([]);
        setGiteaError(
          localError instanceof Error ? localError.message : String(localError),
        );
        if (localError instanceof ApiError && localError.status === 401) {
          reportError(localError);
        }
      }
      if (!next.configured || !next.authenticated) {
        setGiteaRepos([]);
        setGiteaSelected(null);
        return;
      }
      const listed = await api.listGiteaRepos();
      setGiteaRepos(listed.repos);
    } catch (error) {
      setGiteaError(error instanceof Error ? error.message : String(error));
      if (error instanceof ApiError && error.status === 401) {
        reportError(error);
      }
    } finally {
      setGiteaLoading(false);
    }
  }, [reportError]);

  const selectGiteaRepo = useCallback(
    async (repo: GiteaRepo) => {
      setGiteaDetailLoading(true);
      setGiteaSelected(null);
      setGiteaError(null);
      try {
        setGiteaSelected(await api.getGiteaRepo(repo.owner, repo.name));
      } catch (error) {
        const message =
          error instanceof Error ? error.message : String(error);
        setGiteaError(`读取 ${repo.full_name} 详情失败：${message}`);
        if (error instanceof ApiError && error.status === 401) {
          reportError(error);
        }
      } finally {
        setGiteaDetailLoading(false);
      }
    },
    [reportError],
  );

  const cloneGiteaRepo = useCallback(
    async (repo: GiteaRepo, input: GitWorkspaceCloneInput) => {
      setGiteaCloneBusy(true);
      setGiteaError(null);
      try {
        const result = await api.cloneGiteaRepo(repo.owner, repo.name, input);
        setBannerKind("success");
        setBanner(
          `已克隆 ${result.workspace.full_name} 到 ${result.project.root}`,
        );
        await loadGitea();
        setCodeWorkspaceId(result.project.id);
        return true;
      } catch (error) {
        setGiteaError(error instanceof Error ? error.message : String(error));
        if (error instanceof ApiError && error.status === 401) {
          reportError(error);
        }
        return false;
      } finally {
        setGiteaCloneBusy(false);
      }
    },
    [loadGitea, reportError],
  );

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

  const loadUsage = useCallback(async (runId: string) => {
    setUsageLoading(true);
    try {
      setUsage(await api.getUsage({ run_id: runId, run_limit: 100 }));
      setUsageError(null);
    } catch (error) {
      setUsageError(error instanceof Error ? error.message : String(error));
    } finally {
      setUsageLoading(false);
    }
  }, []);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      window.localStorage.setItem("harness-theme", theme);
    } catch {
      // 主题只是本地偏好，写入失败不影响工作台。
    }
    document
      .querySelector('meta[name="theme-color"]')
      ?.setAttribute("content", theme === "dark" ? "#121513" : "#f3f4f2");
  }, [theme]);

  useEffect(() => {
    if (stopped) return;
    void loadHealth();
    void loadRuns();
    void loadCredentials();
    void loadPolicies();
    void loadProjects();
    void loadWorkspaces();
    const timer = window.setInterval(() => void loadHealth(), 15_000);
    return () => window.clearInterval(timer);
  }, [
    loadHealth,
    loadRuns,
    loadCredentials,
    loadPolicies,
    loadProjects,
    loadWorkspaces,
    stopped,
  ]);

  useEffect(() => {
    if (stopped || !inspectorOpen || controlTab !== "gitea") return;
    void loadGitea();
  }, [controlTab, inspectorOpen, loadGitea, stopped]);

  useEffect(() => {
    if (!selectedId) {
      setActions([]);
      setActionsError(null);
      setActionsLoading(false);
      setAgentLoop(null);
      setAgentError(null);
      setAgentLoading(false);
      setUsage(null);
      setUsageError(null);
      setUsageLoading(false);
      return;
    }
    void loadActions(selectedId);
    void loadAgent(selectedId);
  }, [selectedId, loadActions, loadAgent, reloadToken]);

  useEffect(() => {
    if (
      !selectedId ||
      !agentLoop ||
      agentLoop.run_id !== selectedId
    ) {
      if (!agentLoop) {
        setUsage(null);
        setUsageError(null);
        setUsageLoading(false);
      }
      return;
    }
    void loadUsage(selectedId);
  }, [
    selectedId,
    agentLoop,
    reloadToken,
    loadUsage,
  ]);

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

  async function revokeAgentGrant(note: string): Promise<boolean> {
    if (!current) return false;
    return runAgentMutation(() => api.revokeAgentGrant(current.id, note));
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

  async function previewPolicy(
    draft: PolicyDraft,
  ): Promise<PolicyPreviewResult> {
    try {
      return await api.previewPolicy(draft);
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        reportError(error);
      }
      throw error;
    }
  }

  async function savePolicy(
    input: PolicyUpdateInput,
  ): Promise<PolicySaveResult> {
    try {
      return await api.savePolicy(input);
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
      "停止 Harness 后台？正在运行的动作会被终止并标记为中断，未完成的 Agent 循环会中断。停止后可以关闭此页面，下次启动 Harness 重新打开。",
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
            本机后台已退出，端口已释放。可以关闭此页面；下次启动
            Harness 会重新打开工作台。
          </p>
        </div>
      </div>
    );
  }

  const activeTab =
    CONTROL_TABS.find((tab) => tab.id === controlTab) ?? CONTROL_TABS[0];

  function openControl(tab: ControlTab) {
    setControlTab(tab);
    setInspectorOpen(true);
  }

  return (
    <div
      className="app-shell"
      data-inspector={inspectorOpen ? "open" : "closed"}
    >
      <TopBar
        health={health}
        unreachable={unreachable}
        onShutdown={() => void shutdownHarness()}
        shuttingDown={shuttingDown}
        theme={theme}
        onToggleTheme={() =>
          setTheme((current) => (current === "dark" ? "light" : "dark"))
        }
        inspectorOpen={inspectorOpen}
        onToggleInspector={() => setInspectorOpen((open) => !open)}
        showInspector={codeWorkspaceId === null}
      />

      {banner ? (
        <div
          className={`banner${bannerKind === "success" ? " banner-success" : ""}`}
          role={bannerKind === "success" ? "status" : "alert"}
        >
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

      {codeWorkspaceId ? (
        <CodeWorkspace
          projectId={codeWorkspaceId}
          onBack={() => setCodeWorkspaceId(null)}
        />
      ) : (
      <main className="workspace">
        <aside className="panel nav-panel" aria-label="任务导航">
          <button
            type="button"
            className="nav-create"
            onClick={() => openControl("task")}
          >
            <span aria-hidden="true">＋</span>
            新建任务
          </button>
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
              workspaces={workspaces}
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
              onRevokeAgentGrant={revokeAgentGrant}
              onRefreshAgent={() => void loadAgent(current.id)}
              usage={usage}
              usageLoading={usageLoading}
              usageError={usageError}
            />
          ) : (
            <div className="center-state">
              <span className="state-mark" aria-hidden="true">
                H
              </span>
              <h2>选择一个任务</h2>
              <p>
                左侧任务会显示事件时间线；后台写入的事件会通过 SSE 实时到达。
              </p>
              <button
                type="button"
                className="ghost compact"
                onClick={() => openControl("task")}
              >
                新建任务
              </button>
            </div>
          )}
        </section>

        {inspectorOpen ? (
          <button
            type="button"
            className="control-backdrop"
            aria-label="关闭运行控制"
            onClick={() => setInspectorOpen(false)}
          />
        ) : null}

        <aside
          id="run-controls"
          className="panel control-panel"
          aria-label="运行控制"
          hidden={!inspectorOpen}
        >
          <div className="control-heading">
            <div>
              <p className="eyebrow">CONTROL</p>
              <h2>运行控制</h2>
            </div>
            <button
              type="button"
              className="icon-button"
              onClick={() => setInspectorOpen(false)}
              aria-label="关闭运行控制"
              title="关闭运行控制"
            >
              ×
            </button>
          </div>

          <div
            className="control-tabs"
            role="group"
            aria-label="运行控制面板"
          >
            {CONTROL_TABS.map((tab) => (
              <button
                key={tab.id}
                type="button"
                className="control-tab"
                aria-pressed={controlTab === tab.id}
                onClick={() => setControlTab(tab.id)}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <div
            className="control-body"
            role="region"
            aria-label={`运行控制：${activeTab.label}`}
          >
            {controlTab === "task" ? (
              <CreateRunForm
                busy={busy}
                projects={projects}
                workspaces={workspaces}
                onCreate={createRun}
              />
            ) : null}
            {controlTab === "project" ? (
              <ProjectPanel
                projects={projects}
                loading={projectsLoading}
                error={projectsError}
                busy={projectBusy}
                onCreate={createProject}
                onRefresh={() => void loadProjects()}
              />
            ) : null}
            {controlTab === "workspace" ? (
              <WorkspacePanel
                projects={projects}
                onChanged={() => void loadWorkspaces()}
              />
            ) : null}
            {controlTab === "credentials" ? (
              <CredentialPanel
                credentials={credentials}
                loading={credentialsLoading}
                busy={credentialBusy}
                error={credentialError}
                onSave={saveCredential}
                onDelete={deleteCredential}
                onRefresh={() => void loadCredentials()}
              />
            ) : null}
            {controlTab === "policy" ? (
              <PolicyPanel
                summary={policies}
                loading={policiesLoading}
                error={policiesError}
                onRefresh={() => void loadPolicies()}
                onCheck={checkEgress}
                onPreview={previewPolicy}
                onSave={savePolicy}
                onSaved={setPolicies}
              />
            ) : null}
            {controlTab === "model" ? (
              <ModelPanel
                run={current}
                credentials={credentials}
                onProbe={probeModels}
                onChat={sendModelCall}
              />
            ) : null}
            {controlTab === "gitea" ? (
              <GiteaPanel
                status={giteaStatus}
                repos={giteaRepos}
                selected={giteaSelected}
                workspaces={giteaWorkspaces}
                workspaceWarnings={giteaWorkspaceWarnings}
                loading={giteaLoading}
                detailLoading={giteaDetailLoading}
                cloneBusy={giteaCloneBusy}
                error={giteaError}
                onRefresh={() => void loadGitea()}
                onSelect={(repo) => void selectGiteaRepo(repo)}
                onOpenCredentials={() => openControl("credentials")}
                onClone={cloneGiteaRepo}
                onOpenWorkspace={setCodeWorkspaceId}
              />
            ) : null}
            {controlTab === "memory" ? (
              <MemoryPanel onOpenRun={setSelectedId} />
            ) : null}
          </div>
        </aside>
      </main>
      )}

      <footer className="footer">
        <span>M0.2 · Vite + React + TypeScript · 本机回环工作台</span>
        <span>任务、事件与产物仍以 Python 后台为准。</span>
      </footer>
    </div>
  );
}
