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

export type StreamState =
  | "idle"
  | "connecting"
  | "live"
  | "reconnecting"
  | "closed";
