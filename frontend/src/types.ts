export type RunStatus =
  | "created"
  | "running"
  | "interrupted"
  | "succeeded"
  | "failed"
  | "cancelled"
  | "unknown";

export interface Run {
  id: string;
  title: string;
  project: string | null;
  model: string | null;
  workspace_id: string;
  metadata: Record<string, unknown>;
  status: RunStatus;
  created_at: string;
  updated_at: string;
}

export interface Event {
  seq: number;
  run_id: string;
  ts: string;
  type: string;
  payload: Record<string, unknown>;
}

export interface Health {
  status: string;
  version: string;
  pid: number;
  port: number;
  started_at: string;
}

export interface RunCreateInput {
  title: string;
  project: string | null;
  model: string | null;
  workspace_id?: string;
}

export type ExternalState =
  | "not_running"
  | "completed"
  | "running"
  | "unknown";

export type VerifiedExternalState = Exclude<ExternalState, "unknown">;

export interface Checkpoint {
  id: string;
  run_id: string;
  seq: number;
  created_at: string;
  label: string;
  note: string;
  external_state: ExternalState;
}

export interface CheckpointCreateInput {
  label: string;
  note: string;
  external_state: ExternalState;
}

export interface ResumeInput {
  checkpoint_id: string;
  external_state: VerifiedExternalState;
  note: string;
}

export interface Artifact {
  sha256: string;
  size: number;
  media_type: string;
  name: string;
}

export type ActionTool = "run_command" | "list_files" | "read_file";

export type ActionStatus =
  | "pending_approval"
  | "approved"
  | "running"
  | "succeeded"
  | "failed"
  | "timed_out"
  | "cancelled"
  | "rejected"
  | "interrupted";

export interface Project {
  id: string;
  name: string;
  root: string;
  allowed_tools: ActionTool[];
  created_at: string;
  updated_at: string;
}

export interface ProjectCreateInput {
  name: string;
  root: string;
  allowed_tools: ActionTool[];
}

export type WorkspaceKind = "windows_local" | "wsl2" | "ssh_remote";

export interface SshTarget {
  host: string;
  port: number;
  user: string;
  known_hosts: string;
}

export interface Workspace {
  id: string;
  project_id: string;
  name: string;
  kind: WorkspaceKind;
  root: string;
  distro: string;
  ssh?: SshTarget | null;
  created_at: string;
  updated_at: string;
}

export interface WorkspaceCreateInput {
  project_id: string;
  name: string;
  kind: WorkspaceKind;
  root: string;
  distro: string;
  ssh?: SshTarget;
}

export interface WorkspaceCapabilities {
  probe: boolean;
  run: boolean;
  read: boolean;
  write: boolean;
  git: boolean;
  process: boolean;
  desktop: boolean;
}

export interface WorkspaceProbe {
  workspace_id: string;
  project_id: string;
  kind: WorkspaceKind;
  reachable: boolean;
  root_exists: boolean;
  checked_at: string;
  os: string;
  arch: string;
  distro: string;
  shell: string;
  python: string;
  git: string;
  error_type: string;
  error_detail: string;
  capabilities: WorkspaceCapabilities;
}

export interface WorkspaceFileRequest {
  path: string;
  authorize: boolean;
}

export interface WorkspaceFileEntry {
  name: string;
  path: string;
  kind: "file" | "directory" | "symlink" | "other";
  size?: number | null;
}

export interface WorkspaceDirectoryListing {
  workspace_id: string;
  path: string;
  entries: WorkspaceFileEntry[];
  truncated: boolean;
  checked_at: string;
}

export interface WorkspaceFileContent {
  workspace_id: string;
  path: string;
  size: number;
  sha256: string;
  content: string;
  checked_at: string;
}

export interface DirectoryPickResult {
  path: string;
  cancelled: boolean;
}

export interface ToolInfo {
  name: ActionTool;
  description: string;
  approval_required: boolean;
  command_scoped: boolean;
}

export interface ActionCreateInput {
  project_id: string;
  tool: ActionTool;
  argv: string[];
  cwd: string;
  timeout_seconds: number;
  expected_exit_code: number;
  purpose: string;
}

export interface Action {
  id: string;
  run_id: string;
  project_id: string;
  project_name: string;
  workspace_id: string;
  workspace_name: string;
  target_kind: string;
  target_root: string;
  target_distro: string;
  pid_scope: string;
  stop_result: string;
  tool: ActionTool;
  argv: string[];
  path: string;
  resolved_path: string;
  resolved_executable: string;
  cwd: string;
  timeout_seconds: number;
  expected_exit_code: number;
  purpose: string;
  status: ActionStatus;
  created_at: string;
  updated_at: string;
  approved_at: string | null;
  approval_note: string;
  approval_source: "manual" | "grant";
  grant_id: string;
  cancel_note: string;
  started_at: string | null;
  finished_at: string | null;
  pid: number | null;
  exit_code: number | null;
  duration_ms: number | null;
  timed_out: boolean;
  cancel_requested: boolean;
  stdout_artifact: Artifact | null;
  stderr_artifact: Artifact | null;
  stdout_bytes: number;
  stderr_bytes: number;
  stdout_truncated: boolean;
  stderr_truncated: boolean;
  file_artifact: Artifact | null;
  file_size: number;
  file_sha256: string;
  file_entries: WorkspaceFileEntry[];
  file_truncated: boolean;
  error_type: string;
  error_detail: string;
  policy_mode: string;
  policy_fingerprint: string;
}

export interface ActionView extends Action {
  stdout_preview: string;
  stderr_preview: string;
  file_preview: string;
}

export type AgentStatus =
  | "requesting"
  | "waiting_action"
  | "completed"
  | "failed"
  | "limit_reached"
  | "cancelled"
  | "interrupted";

export interface AgentToolCall {
  id: string;
  name: string;
  arguments: string;
}

export interface AgentMessage {
  role: "system" | "user" | "assistant" | "tool";
  content: string;
  tool_calls: AgentToolCall[];
  tool_call_id: string | null;
}

export type ReadOnlyTool = "list_files" | "read_file";

export type GrantStatus =
  | "active"
  | "ended"
  | "revoked"
  | "expired"
  | "interrupted";

export interface AutonomyGrantRequest {
  tools: ReadOnlyTool[];
  max_wall_clock_seconds: number;
}

export interface AutonomyGrant {
  id: string;
  status: GrantStatus;
  project_id: string;
  project_name: string;
  workspace_id: string;
  provider: string;
  profile: string;
  model: string;
  tools: ReadOnlyTool[];
  data_classes: DataClass[];
  max_steps: number;
  max_wall_clock_seconds: number;
  started_at: string;
  expires_at: string;
  ended_at: string;
  end_reason: string;
}

export interface AgentLoop {
  id: string;
  run_id: string;
  project_id: string;
  project_name: string;
  provider: string;
  profile: string;
  model: string;
  prompt: string;
  data_classes: DataClass[];
  allowed_tools: ActionTool[];
  temperature: number | null;
  max_tokens: number;
  max_steps: number;
  max_total_tokens: number;
  grant: AutonomyGrant | null;
  status: AgentStatus;
  steps: number;
  tokens_used: number;
  usage_unknown: boolean;
  messages: AgentMessage[];
  action_ids: string[];
  last_action_id: string | null;
  last_tool_call_id: string | null;
  last_assistant_text: string;
  error_type: string;
  error_detail: string;
  created_at: string;
  updated_at: string;
}

export interface AgentLoopView extends AgentLoop {
  last_action: ActionView | null;
  wall_clock_remaining_seconds: number;
}

export interface AgentLoopCreateInput {
  provider: string;
  profile: string;
  model: string;
  prompt: string;
  data_classes: DataClass[];
  temperature: number | null;
  max_tokens: number;
  max_steps: number;
  max_total_tokens: number;
  grant?: AutonomyGrantRequest;
}

export interface Credential {
  provider: string;
  profile: string;
  display_name: string;
  masked: string;
  fingerprint: string;
  updated_at: string;
}

export interface CredentialSaveInput {
  provider: string;
  profile: string;
  display_name: string | null;
  key: string;
}

export type DataClass =
  | "prompt"
  | "metadata"
  | "code"
  | "logs"
  | "screenshots"
  | "memory"
  | "metrics"
  | "artifacts";

export type PolicyMode = "local_only" | "cloud_allowed";

export interface PolicyProject {
  project: string;
  mode: PolicyMode;
  allowed_models: string[];
  allowed_data: DataClass[];
  authorized_by: string;
  authorized_at: string;
  notes: string;
}

export interface PolicyIssue {
  project: string;
  message: string;
}

export interface PolicySummary {
  path: string;
  exists: boolean;
  default_decision: "deny";
  fingerprint: string;
  projects: PolicyProject[];
  issues: PolicyIssue[];
}

export interface PolicyDraft {
  project: string;
  mode: PolicyMode;
  allowed_models: string[];
  allowed_data: DataClass[];
  authorized_by: string;
  authorized_at: string;
  notes: string;
}

export interface PolicyUpdateInput extends PolicyDraft {
  expected_fingerprint: string;
}

export interface PolicyPreviewResult {
  valid: boolean;
  toml: string;
  diff: string;
  issues: string[];
  fingerprint: string;
}

export interface PolicySaveResult {
  summary: PolicySummary;
  backup: string | null;
  diff: string;
}

export interface EgressCheckInput {
  project: string;
  model: string;
  data_classes: DataClass[];
}

export interface EgressDecision {
  allowed: boolean;
  project: string;
  model: string;
  data_classes: string[];
  mode: string;
  reasons: string[];
  detail: string;
  policy_fingerprint: string;
}

export interface ModelProbeInput {
  provider: string;
  profile: string;
}

export interface ModelProbeResult {
  provider: string;
  base_url: string;
  models: string[];
  latency_ms: number;
}

export interface ModelChatInput {
  provider: string;
  profile: string;
  model: string;
  prompt: string;
  data_classes: DataClass[];
  temperature: number | null;
  max_tokens: number | null;
}

export interface ModelUsage {
  prompt_tokens: number | null;
  completion_tokens: number | null;
  total_tokens: number | null;
}

export interface ModelChatResult {
  run_id: string;
  provider: string;
  profile: string;
  model: string;
  response_model: string;
  request_id: string;
  content: string;
  finish_reason: string;
  usage: ModelUsage;
  latency_ms: number;
  data_classes: DataClass[];
  policy_fingerprint: string;
}

export type UsageOutcome = "ok" | "failed" | "unresolved";

export interface UsageEntry {
  run_id: string;
  run_title: string;
  project: string;
  loop_id: string;
  step: number;
  provider: string;
  model: string;
  tool: string;
  data_classes: DataClass[];
  primary_data_class: string;
  outcome: UsageOutcome;
  error_type: string;
  stage: string;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  total_tokens: number | null;
  usage_unknown: boolean;
  latency_ms: number;
  requested_at: string;
}

export interface UsageBucket {
  key: string;
  label: string;
  calls: number;
  known_usage_calls: number;
  unknown_usage_calls: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  failures: number;
  unresolved: number;
  latency_ms: number;
}

export interface UsageLedger {
  generated_at: string;
  incomplete: boolean;
  scanned_runs: number;
  run_limit: number;
  truncated: boolean;
  calls: number;
  known_usage_calls: number;
  unknown_usage_calls: number;
  failures: number;
  unresolved: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  latency_ms: number;
  issues: string[];
  entries: UsageEntry[];
  by_project: UsageBucket[];
  by_run: UsageBucket[];
  by_model: UsageBucket[];
  by_tool: UsageBucket[];
  by_data_class: UsageBucket[];
}

export type StreamState =
  | "idle"
  | "connecting"
  | "live"
  | "reconnecting"
  | "closed";

export interface GiteaUser {
  login: string;
  full_name: string;
}

export interface GiteaStatus {
  configured: boolean;
  base_url: string;
  provider: string;
  profile: string;
  reachable: boolean;
  authenticated: boolean;
  version: string;
  user: GiteaUser | null;
  detail: string;
  checked_at: string;
}

export interface GiteaRepo {
  id: number;
  owner: string;
  name: string;
  full_name: string;
  private: boolean;
  description: string;
  default_branch: string;
  html_url: string;
  updated_at: string;
}

export interface GiteaRepoList {
  repos: GiteaRepo[];
  truncated: boolean;
}

export interface GiteaBranch {
  name: string;
  protected: boolean;
  commit_id: string;
  message: string;
}

export interface GiteaCommit {
  sha: string;
  message: string;
  author: string;
  date: string;
  html_url: string;
}

export interface GiteaPullRequest {
  number: number;
  title: string;
  state: string;
  user: string;
  head: string;
  base: string;
  updated_at: string;
  html_url: string;
}

export interface GiteaIssue {
  number: number;
  title: string;
  state: string;
  user: string;
  updated_at: string;
  html_url: string;
}

export interface GiteaRepoDetail {
  repo: GiteaRepo;
  branches: GiteaBranch[];
  commits: GiteaCommit[];
  pulls: GiteaPullRequest[];
  issues: GiteaIssue[];
}

export interface GitChange {
  code: string;
  path: string;
  kind: string;
}

export interface GitWorkspaceSummary {
  project_id: string;
  project_name: string;
  root: string;
  owner: string;
  repo: string;
  full_name: string;
  remote_url: string;
  branch: string;
  upstream: string;
  ahead: number;
  behind: number;
  dirty: boolean;
  change_count: number;
  last_commit: string;
  last_commit_subject: string;
  last_commit_author: string;
  last_commit_at: string;
}

export interface GitWorkspaceStatus extends GitWorkspaceSummary {
  changes: GitChange[];
  changes_truncated: boolean;
  diffstat: string;
  diffstat_truncated: boolean;
}

export interface GitWorkspaceList {
  workspaces: GitWorkspaceSummary[];
  warnings: string[];
}

export interface GitWorkspaceDiff {
  project_id: string;
  full_name: string;
  diff: string;
  truncated: boolean;
}

export interface GitWriteContext {
  project_id: string;
  full_name: string;
  current_branch: string;
  default_branch: string;
  branch_protected: boolean;
  branch_on_remote: boolean;
  local_branches: string[];
  remote_branches: string[];
  protected_branches: string[];
  identity_name: string;
  identity_email: string;
  identity_detail: string;
  ahead: number;
  behind: number;
}

export interface GitBranchCreateInput {
  name: string;
  base: string;
}

export interface GitBranchCreateResult {
  ok: boolean;
  message: string;
  branch: string;
  base: string;
  output: string;
  output_truncated: boolean;
  workspace: GitWorkspaceStatus;
}

export interface GitCommitInput {
  message: string;
  paths: string[];
}

export interface GitCommitResult {
  ok: boolean;
  message: string;
  commit: string;
  author: string;
  output: string;
  output_truncated: boolean;
  workspace: GitWorkspaceStatus;
}

export interface GitPushInput {
  confirm: boolean;
}

export interface GitPushResult {
  ok: boolean;
  message: string;
  branch: string;
  output: string;
  output_truncated: boolean;
  workspace: GitWorkspaceStatus;
}

export interface GitPullRequestInput {
  title: string;
  body: string;
  base: string;
  confirm: boolean;
}

export interface GitPullRequestResult {
  ok: boolean;
  message: string;
  pull: GiteaPullRequest;
}

export interface GitWorkspaceCloneInput {
  destination: string;
  project_name: string;
  allow_run_command: boolean;
}

export interface GitWorkspaceCloneResult {
  project: Project;
  workspace: GitWorkspaceSummary;
  output: string;
  output_truncated: boolean;
}

export interface GitWorkspaceOperation {
  ok: boolean;
  message: string;
  output: string;
  output_truncated: boolean;
  workspace: GitWorkspaceStatus;
}

export type MemoryDocKind = "run" | "event" | "artifact";

export interface MemoryHit {
  doc_id: string;
  kind: MemoryDocKind;
  run_id: string;
  project: string;
  title: string;
  snippet: string;
  status: string;
  model: string;
  created_at: string;
  updated_at: string;
  workspace_id: string;
  rank: number | null;
}

export interface MemorySearchResult {
  query: string;
  total: number;
  hits: MemoryHit[];
  indexed_at: string;
}

export interface MemoryStatus {
  available: boolean;
  detail: string;
  tokenizer: string;
  docs: number;
  runs_indexed: number;
  events_indexed: number;
  artifacts_indexed: number;
  last_sync_at: string;
  sync_error: string;
  runs_truncated: boolean;
  workspace_id: string;
}

export interface MemoryTimelineEntry {
  run_id: string;
  title: string;
  project: string;
  status: string;
  model: string;
  event_count: number;
  created_at: string;
  updated_at: string;
  workspace_id: string;
}

export interface MemoryTimeline {
  project: string;
  entries: MemoryTimelineEntry[];
  indexed_at: string;
}

export interface ResumeSummaryCheckpoint {
  id: string;
  seq: number;
  label: string;
  external_state: string;
  created_at: string;
}

export interface ResumeSummaryEvent {
  seq: number;
  ts: string;
  type: string;
  summary: string;
}

export interface ResumeSummaryArtifact {
  sha256: string;
  name: string;
  media_type: string;
  size: number;
  seq: number;
}

export interface ResumeSummaryAction {
  action_id: string;
  tool: string;
  status: string;
  purpose: string;
  exit_code: number | null;
}

export interface ResumeSummaryModelCall {
  provider: string;
  model: string;
  status: "requested" | "responded" | "failed";
  ts: string;
}

export interface ResumeSummary {
  run_id: string;
  title: string;
  project: string;
  model: string;
  status: RunStatus;
  created_at: string;
  updated_at: string;
  event_count: number;
  checkpoints: ResumeSummaryCheckpoint[];
  latest_events: ResumeSummaryEvent[];
  artifacts: ResumeSummaryArtifact[];
  actions: ResumeSummaryAction[];
  recent_model_calls: ResumeSummaryModelCall[];
  next_steps: string[];
  generated_at: string;
  source: "deterministic_rules";
  model_calls_made: 0;
  workspace_id: string;
}
