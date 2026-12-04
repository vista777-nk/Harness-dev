import type {
  ActionCreateInput,
  ActionView,
  AgentLoopCreateInput,
  AgentLoopView,
  Checkpoint,
  CheckpointCreateInput,
  Credential,
  CredentialSaveInput,
  DirectoryPickResult,
  EgressCheckInput,
  EgressDecision,
  Event,
  GiteaRepoDetail,
  GiteaRepoList,
  GiteaStatus,
  GitBranchCreateInput,
  GitBranchCreateResult,
  GitCommitInput,
  GitCommitResult,
  GitPullRequestInput,
  GitPullRequestResult,
  GitPushInput,
  GitPushResult,
  GitWorkspaceCloneInput,
  GitWorkspaceCloneResult,
  GitWorkspaceDiff,
  GitWorkspaceList,
  GitWorkspaceOperation,
  GitWorkspaceStatus,
  GitWriteContext,
  Health,
  MemoryDocKind,
  MemorySearchResult,
  MemoryStatus,
  MemoryTimeline,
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
  ResumeSummary,
  Run,
  RunCreateInput,
  RunStatus,
  ToolInfo,
  UsageLedger,
  Workspace,
  WorkspaceCreateInput,
  WorkspaceDirectoryListing,
  WorkspaceFileContent,
  WorkspaceFileRequest,
  WorkspaceProbe,
} from "./types";

export class ApiError extends Error {
  readonly status: number;
  readonly body: unknown;

  constructor(status: number, message: string, body?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.body = body;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  let response: Response;
  try {
    response = await fetch(path, {
      credentials: "same-origin",
      ...init,
      headers,
    });
  } catch {
    throw new ApiError(0, "无法连接本机后台");
  }

  if (!response.ok) {
    const raw = await response.text();
    let detail = raw;
    let parsedBody: unknown;
    try {
      parsedBody = JSON.parse(raw) as unknown;
      if (
        typeof parsedBody === "object" &&
        parsedBody !== null &&
        typeof (parsedBody as { detail?: unknown }).detail === "string"
      ) {
        detail = (parsedBody as { detail: string }).detail;
      }
    } catch {
      // Keep the raw body when it is not JSON.
    }
    throw new ApiError(
      response.status,
      detail || response.statusText,
      parsedBody,
    );
  }

  if (response.status === 204) {
    return undefined as T;
  }
  const contentType = response.headers.get("content-type") ?? "";
  return (
    contentType.includes("application/json")
      ? await response.json()
      : await response.text()
  ) as T;
}

export const api = {
  health: () => request<Health>("/api/health"),

  shutdown: () =>
    request<{ status: string }>("/api/shutdown", { method: "POST" }),

  pickDirectory: () =>
    request<DirectoryPickResult>("/api/system/pick-directory", {
      method: "POST",
    }),

  listRuns: () => request<Run[]>("/api/runs"),

  createRun: (input: RunCreateInput) =>
    request<Run>("/api/runs", {
      method: "POST",
      body: JSON.stringify({
        ...input,
        metadata: { ui: "react" },
      }),
    }),

  getRun: (runId: string) =>
    request<Run>(`/api/runs/${encodeURIComponent(runId)}`),

  listEvents: (runId: string) =>
    request<Event[]>(`/api/runs/${encodeURIComponent(runId)}/events`),

  appendEvent: (runId: string, type: string, payload: Record<string, unknown>) =>
    request<Event>(`/api/runs/${encodeURIComponent(runId)}/events`, {
      method: "POST",
      body: JSON.stringify({ type, payload }),
    }),

  updateRunStatus: (runId: string, status: RunStatus) =>
    request<Run>(`/api/runs/${encodeURIComponent(runId)}`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    }),

  listCheckpoints: (runId: string) =>
    request<Checkpoint[]>(
      `/api/runs/${encodeURIComponent(runId)}/checkpoints`,
    ),

  createCheckpoint: (runId: string, input: CheckpointCreateInput) =>
    request<Checkpoint>(
      `/api/runs/${encodeURIComponent(runId)}/checkpoints`,
      {
        method: "POST",
        body: JSON.stringify(input),
      },
    ),

  resumeRun: (runId: string, input: ResumeInput) =>
    request<Run>(`/api/runs/${encodeURIComponent(runId)}/resume`, {
      method: "POST",
      body: JSON.stringify(input),
    }),

  listTools: () => request<ToolInfo[]>("/api/tools"),

  listProjects: () => request<Project[]>("/api/projects"),

  createProject: (input: ProjectCreateInput) =>
    request<Project>("/api/projects", {
      method: "POST",
      body: JSON.stringify(input),
    }),

  listWorkspaces: (projectId?: string) => {
    const search = new URLSearchParams();
    if (projectId) search.set("project_id", projectId);
    const suffix = search.toString();
    return request<Workspace[]>(
      `/api/workspaces${suffix ? `?${suffix}` : ""}`,
    );
  },

  getWorkspace: (workspaceId: string) =>
    request<Workspace>(
      `/api/workspaces/${encodeURIComponent(workspaceId)}`,
    ),

  createWorkspace: (input: WorkspaceCreateInput) =>
    request<Workspace>("/api/workspaces", {
      method: "POST",
      body: JSON.stringify(input),
    }),

  deleteWorkspace: (workspaceId: string) =>
    request<Workspace>(
      `/api/workspaces/${encodeURIComponent(workspaceId)}`,
      { method: "DELETE" },
    ),

  probeWorkspace: (workspaceId: string) =>
    request<WorkspaceProbe>(
      `/api/workspaces/${encodeURIComponent(workspaceId)}/probe`,
      { method: "POST" },
    ),

  listWorkspaceFiles: (workspaceId: string, input: WorkspaceFileRequest) =>
    request<WorkspaceDirectoryListing>(
      `/api/workspaces/${encodeURIComponent(workspaceId)}/files/list`,
      { method: "POST", body: JSON.stringify(input) },
    ),

  readWorkspaceFile: (workspaceId: string, input: WorkspaceFileRequest) =>
    request<WorkspaceFileContent>(
      `/api/workspaces/${encodeURIComponent(workspaceId)}/files/read`,
      { method: "POST", body: JSON.stringify(input) },
    ),

  listActions: (runId: string) =>
    request<ActionView[]>(`/api/runs/${encodeURIComponent(runId)}/actions`),

  createAction: (runId: string, input: ActionCreateInput) =>
    request<ActionView>(`/api/runs/${encodeURIComponent(runId)}/actions`, {
      method: "POST",
      body: JSON.stringify(input),
    }),

  approveAction: (actionId: string, note: string) =>
    request<ActionView>(
      `/api/actions/${encodeURIComponent(actionId)}/approve`,
      { method: "POST", body: JSON.stringify({ note }) },
    ),

  rejectAction: (actionId: string, note: string) =>
    request<ActionView>(`/api/actions/${encodeURIComponent(actionId)}/reject`, {
      method: "POST",
      body: JSON.stringify({ note }),
    }),

  cancelAction: (actionId: string, note: string) =>
    request<ActionView>(`/api/actions/${encodeURIComponent(actionId)}/cancel`, {
      method: "POST",
      body: JSON.stringify({ note }),
    }),

  executeAction: (actionId: string) =>
    request<ActionView>(
      `/api/actions/${encodeURIComponent(actionId)}/execute`,
      { method: "POST" },
    ),

  getAgent: (runId: string) =>
    request<AgentLoopView | null>(
      `/api/runs/${encodeURIComponent(runId)}/agent`,
    ),

  startAgent: (runId: string, input: AgentLoopCreateInput) =>
    request<AgentLoopView>(
      `/api/runs/${encodeURIComponent(runId)}/agent/start`,
      { method: "POST", body: JSON.stringify(input) },
    ),

  continueAgent: (runId: string) =>
    request<AgentLoopView>(
      `/api/runs/${encodeURIComponent(runId)}/agent/continue`,
      { method: "POST" },
    ),

  cancelAgent: (runId: string, note: string) =>
    request<AgentLoopView>(
      `/api/runs/${encodeURIComponent(runId)}/agent/cancel`,
      { method: "POST", body: JSON.stringify({ note }) },
    ),

  revokeAgentGrant: (runId: string, note: string) =>
    request<AgentLoopView>(
      `/api/runs/${encodeURIComponent(runId)}/agent/grant/revoke`,
      { method: "POST", body: JSON.stringify({ note }) },
    ),

  getUsage: (params: {
    run_id?: string;
    project?: string;
    model?: string;
    tool?: string;
    data_class?: string;
    run_limit?: number;
  } = {}) => {
    const search = new URLSearchParams();
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== "") search.set(key, String(value));
    }
    const suffix = search.toString();
    return request<UsageLedger>(`/api/usage${suffix ? `?${suffix}` : ""}`);
  },

  listCredentials: () => request<Credential[]>("/api/credentials"),

  saveCredential: (input: CredentialSaveInput) =>
    request<Credential>(
      `/api/credentials/${encodeURIComponent(input.provider)}/${encodeURIComponent(input.profile)}`,
      {
        method: "PUT",
        body: JSON.stringify({
          key: input.key,
          display_name: input.display_name,
        }),
      },
    ),

  deleteCredential: (provider: string, profile: string) =>
    request<void>(
      `/api/credentials/${encodeURIComponent(provider)}/${encodeURIComponent(profile)}`,
      { method: "DELETE" },
    ),

  getPolicies: () => request<PolicySummary>("/api/policies"),

  previewPolicy: (draft: PolicyDraft) =>
    request<PolicyPreviewResult>("/api/policies/preview", {
      method: "POST",
      body: JSON.stringify(draft),
    }),

  savePolicy: (input: PolicyUpdateInput) =>
    request<PolicySaveResult>("/api/policies", {
      method: "POST",
      body: JSON.stringify(input),
    }),

  memoryStatus: () => request<MemoryStatus>("/api/memory/status"),

  searchMemory: (params: {
    q: string;
    project?: string;
    run_id?: string;
    kind?: MemoryDocKind;
    limit?: number;
  }) => {
    const search = new URLSearchParams({ q: params.q });
    if (params.project) search.set("project", params.project);
    if (params.run_id) search.set("run_id", params.run_id);
    if (params.kind) search.set("kind", params.kind);
    if (params.limit) search.set("limit", String(params.limit));
    return request<MemorySearchResult>(
      `/api/memory/search?${search.toString()}`,
    );
  },

  memoryTimeline: (project?: string, limit?: number) => {
    const search = new URLSearchParams();
    if (project) search.set("project", project);
    if (limit) search.set("limit", String(limit));
    const suffix = search.toString();
    return request<MemoryTimeline>(
      `/api/memory/timeline${suffix ? `?${suffix}` : ""}`,
    );
  },

  rebuildMemory: () =>
    request<MemoryStatus>("/api/memory/rebuild", { method: "POST" }),

  resumeSummary: (runId: string) =>
    request<ResumeSummary>(
      `/api/runs/${encodeURIComponent(runId)}/resume-summary`,
    ),

  checkEgress: async (input: EgressCheckInput): Promise<EgressDecision> => {
    try {
      return await request<EgressDecision>("/api/egress/check", {
        method: "POST",
        body: JSON.stringify(input),
      });
    } catch (error) {
      if (
        error instanceof ApiError &&
        error.status === 403 &&
        typeof error.body === "object" &&
        error.body !== null &&
        typeof (error.body as { allowed?: unknown }).allowed === "boolean"
      ) {
        return error.body as EgressDecision;
      }
      throw error;
    }
  },

  probeModels: (input: ModelProbeInput) =>
    request<ModelProbeResult>("/api/models/probe", {
      method: "POST",
      body: JSON.stringify(input),
    }),

  chatModel: (runId: string, input: ModelChatInput) =>
    request<ModelChatResult>(
      `/api/runs/${encodeURIComponent(runId)}/model/chat`,
      {
        method: "POST",
        body: JSON.stringify(input),
      },
    ),

  giteaStatus: () => request<GiteaStatus>("/api/gitea/status"),

  listGiteaRepos: () => request<GiteaRepoList>("/api/gitea/repos"),

  getGiteaRepo: (owner: string, repo: string) =>
    request<GiteaRepoDetail>(
      `/api/gitea/repos/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}`,
    ),

  listGitWorkspaces: () =>
    request<GitWorkspaceList>("/api/gitea/workspaces"),

  cloneGiteaRepo: (
    owner: string,
    repo: string,
    input: GitWorkspaceCloneInput,
  ) =>
    request<GitWorkspaceCloneResult>(
      `/api/gitea/repos/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}/clone`,
      { method: "POST", body: JSON.stringify(input) },
    ),

  getGitWorkspace: (projectId: string) =>
    request<GitWorkspaceStatus>(
      `/api/gitea/workspaces/${encodeURIComponent(projectId)}`,
    ),

  getGitWorkspaceDiff: (projectId: string) =>
    request<GitWorkspaceDiff>(
      `/api/gitea/workspaces/${encodeURIComponent(projectId)}/diff`,
    ),

  fetchGitWorkspace: (projectId: string) =>
    request<GitWorkspaceOperation>(
      `/api/gitea/workspaces/${encodeURIComponent(projectId)}/fetch`,
      { method: "POST" },
    ),

  pullGitWorkspace: (projectId: string) =>
    request<GitWorkspaceOperation>(
      `/api/gitea/workspaces/${encodeURIComponent(projectId)}/pull`,
      { method: "POST" },
    ),

  getGitWriteContext: (projectId: string) =>
    request<GitWriteContext>(
      `/api/gitea/workspaces/${encodeURIComponent(projectId)}/write-context`,
    ),

  createGitBranch: (projectId: string, input: GitBranchCreateInput) =>
    request<GitBranchCreateResult>(
      `/api/gitea/workspaces/${encodeURIComponent(projectId)}/branches`,
      { method: "POST", body: JSON.stringify(input) },
    ),

  commitGitWorkspace: (projectId: string, input: GitCommitInput) =>
    request<GitCommitResult>(
      `/api/gitea/workspaces/${encodeURIComponent(projectId)}/commit`,
      { method: "POST", body: JSON.stringify(input) },
    ),

  pushGitWorkspace: (projectId: string, input: GitPushInput) =>
    request<GitPushResult>(
      `/api/gitea/workspaces/${encodeURIComponent(projectId)}/push`,
      { method: "POST", body: JSON.stringify(input) },
    ),

  createGitPullRequest: (
    projectId: string,
    input: GitPullRequestInput,
  ) =>
    request<GitPullRequestResult>(
      `/api/gitea/workspaces/${encodeURIComponent(projectId)}/pull-requests`,
      { method: "POST", body: JSON.stringify(input) },
    ),
};

export function streamUrl(runId: string, after: number): string {
  return `/api/runs/${encodeURIComponent(runId)}/stream?after=${Math.max(after, 0)}`;
}
