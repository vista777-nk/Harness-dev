export type RunStatus =
  | "created"
  | "running"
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

export type StreamState =
  | "idle"
  | "connecting"
  | "live"
  | "reconnecting"
  | "closed";
